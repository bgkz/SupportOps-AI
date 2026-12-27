from unittest.mock import patch

import pytest
from fastapi import HTTPException

from backend.services.demo_limits import consume_limit


def test_limit_rejects_excess_requests():
    with patch("backend.services.demo_limits.redis_connection") as redis:
        redis.eval.return_value = 11
        with pytest.raises(HTTPException) as exc:
            consume_limit("demo:tickets:example", 10)
    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == "3600"


def test_limit_increments_with_atomic_expiry():
    with patch("backend.services.demo_limits.redis_connection") as redis:
        redis.eval.return_value = 1
        consume_limit("demo:starts:test", 5)
    script, keys, key, ttl = redis.eval.call_args.args
    assert "INCR" in script and "EXPIRE" in script
    assert (keys, key, ttl) == (1, "demo:starts:test", 3600)
