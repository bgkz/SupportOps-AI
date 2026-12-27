"""Exercise real Redis sessions and atomic limits against a TEST Redis only."""
import os
from unittest.mock import patch
from uuid import uuid4

import pytest
from redis import Redis

from backend.dependencies.auth import get_sessions_service
from backend.main import app
from backend.services.sessions_service import SessionsService


@pytest.mark.skipif(not os.getenv("TEST_REDIS_URL"), reason="Separate TEST_REDIS_URL required")
def test_real_sessions_limits_and_logout(client, db):
    redis = Redis.from_url(os.environ["TEST_REDIS_URL"])
    previous = app.dependency_overrides.copy()
    sessions = SessionsService(redis)
    app.dependency_overrides[get_sessions_service] = lambda: sessions
    keys_before = set(redis.scan_iter("demo:*"))
    session_keys = []
    try:
        with patch("backend.routes.demo.DEMO_ENABLED", True), patch("backend.services.demo_service.DEMO_ENABLED", True), patch("backend.services.demo_limits.redis_connection", redis), patch("backend.routes.tickets.job.enqueue") as enqueue:
            started = client.post("/demo/start")
            assert started.status_code == 200
            old_session = client.cookies.get("session_id")
            session_keys.append(f"session:{old_session}")
            assert client.get("/auth/me").json()["user_role"] == "customer"
            assert len(client.get(f"/orders/{started.json()['id']}").json()) == 3
            for attempt in range(11):
                response = client.post("/tickets/", headers={"Idempotency-Key": str(uuid4())}, json={
                    "order_number": "AB-0042", "text": f"Meine Bestellung ist beschädigt. Anfrage {attempt}.",
                })
                assert response.status_code == (200 if attempt < 10 else 429)
            assert enqueue.call_count == 10
            assert client.post("/demo/role", json={"role": "support_agent", "workspace_id": str(uuid4())}).status_code == 422
            switched = client.post("/demo/role", json={"role": "support_agent"})
            assert switched.status_code == 200
            session_keys.append(f"session:{client.cookies.get('session_id')}")
            assert redis.get(f"session:{old_session}") is None
            assert client.get("/auth/me").json()["user_role"] == "support_agent"
            assert len(client.get("/tickets/").json()) == 10
            assert client.post("/auth/logout").status_code == 204
            assert client.get("/auth/me").status_code == 401
            for key in session_keys:
                assert redis.get(key) is None
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        new_keys = set(redis.scan_iter("demo:*")) - keys_before
        if new_keys:
            redis.delete(*new_keys)
        if session_keys:
            redis.delete(*session_keys)
        redis.close()
