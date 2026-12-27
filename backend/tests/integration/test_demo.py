from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from backend.dependencies.auth import get_current_user, get_sessions_service
from backend.exceptions.tickets import TicketApprovalPermissionError
from backend.jobs import claim_ticket, mark_ticket_failed, save_workflow_result
from backend.main import app
from backend.models.orders import Orders
from backend.models.tickets import Tickets, TicketStatus
from backend.models.users import Users, UserRole
from backend.repositories.tickets_repository import TicketsRepository
from backend.services.demo_service import seed_demo, cleanup_expired_demos, require_active_demo
from backend.services.tickets_service import TicketsService
from backend.services.users_service import UsersService
from backend.repositories.users_repository import UsersRepository


@pytest.fixture
def workspace(db):
    users = seed_demo(db, uuid4())
    db.commit()
    return users


def add_ticket(db, user, status=TicketStatus.PENDING, **kwargs):
    ticket = Tickets(user_id=user.id, text="Meine Bestellung AB-0042 ist beschädigt.", status=status, **kwargs)
    db.add(ticket)
    db.commit()
    return ticket


def test_seed_is_idempotent_and_orders_are_scoped(db, workspace):
    again = seed_demo(db, workspace[UserRole.CUSTOMER].demo_workspace_id)
    second = seed_demo(db, uuid4())
    assert again[UserRole.CUSTOMER].id == workspace[UserRole.CUSTOMER].id
    assert db.scalar(select(func.count()).select_from(Orders)) == 6
    assert second[UserRole.CUSTOMER].id != again[UserRole.CUSTOMER].id


def test_support_visibility_and_approval_are_isolated(db, workspace):
    other = seed_demo(db, uuid4())
    db.commit()
    own = add_ticket(db, workspace[UserRole.CUSTOMER])
    foreign = add_ticket(db, other[UserRole.CUSTOMER])
    regular = Users(email=f"regular-{uuid4().hex}@example.com", user_role=UserRole.CUSTOMER,
                    hashed_password=workspace[UserRole.CUSTOMER].hashed_password)
    db.add(regular)
    db.commit()
    regular_ticket = add_ticket(db, regular)
    repo = TicketsRepository(db)
    service = TicketsService(repo, UsersService(UsersRepository(db)), Mock())
    agent = workspace[UserRole.SUPPORT_AGENT]
    assert [ticket.id for ticket in service.get_all_tickets(agent)] == [own.id]
    with pytest.raises(TicketApprovalPermissionError):
        service.get_visible_ticket(foreign.id, agent)
    with pytest.raises(TicketApprovalPermissionError), patch("backend.services.tickets_service.resume_ticket_workflow") as resume:
        service.approve_ticket(foreign.id, SimpleNamespace(approved=True), agent)
    resume.assert_not_called()
    # Regular support accounts cannot see demo tickets either.
    regular_agent = SimpleNamespace(demo_workspace_id=None)
    assert [ticket.id for ticket in service.get_all_tickets(regular_agent)] == [regular_ticket.id]
    with pytest.raises(TicketApprovalPermissionError):
        service.get_visible_ticket(regular_ticket.id, agent)


def test_worker_claim_is_exclusive_and_failure_is_visible(db, workspace):
    ticket = add_ticket(db, workspace[UserRole.CUSTOMER])
    # Use the test connection only; never the application's configured DB.
    from sqlalchemy.orm import sessionmaker
    sessions = sessionmaker(bind=db.get_bind(), join_transaction_mode="create_savepoint", expire_on_commit=False)
    with patch("backend.jobs.SessionLocal", sessions):
        claimed = claim_ticket(ticket.id)
        assert claimed.status == TicketStatus.PROCESSING
        assert claim_ticket(ticket.id) is None
        mark_ticket_failed(ticket.id)
    db.expire_all()
    assert db.get(Tickets, ticket.id).status == TicketStatus.FAILED


def test_stale_timeout_does_not_change_other_workspaces(db, workspace):
    other = seed_demo(db, uuid4())
    old = (datetime.now(UTC) - timedelta(minutes=11)).replace(tzinfo=None)
    mine = add_ticket(db, workspace[UserRole.CUSTOMER], TicketStatus.PROCESSING, updated_at=old)
    theirs = add_ticket(db, other[UserRole.CUSTOMER], TicketStatus.PROCESSING, updated_at=old)
    TicketsRepository(db).expire_stale(workspace_id=workspace[UserRole.CUSTOMER].demo_workspace_id)
    assert mine.status == TicketStatus.FAILED
    assert mine.review_reason == "processing_timeout"
    assert theirs.status == TicketStatus.PROCESSING


def test_cleanup_removes_only_expired_demo_data(db, workspace):
    active = seed_demo(db, uuid4())
    customer = workspace[UserRole.CUSTOMER]
    add_ticket(db, customer)
    for user in workspace.values():
        user.created_at = (datetime.now(UTC) - timedelta(hours=2)).replace(tzinfo=None)
    db.commit()
    assert cleanup_expired_demos(db) == 2
    db.flush()
    assert db.scalar(select(func.count()).select_from(Orders)) == 3
    assert db.scalar(select(func.count()).select_from(Tickets)) == 0
    assert db.get(Users, active[UserRole.CUSTOMER].id) is not None


def test_expired_demo_is_rejected(workspace):
    user = workspace[UserRole.CUSTOMER]
    user.created_at = datetime.now(UTC) - timedelta(hours=2)
    with patch("backend.services.demo_service.DEMO_ENABLED", True), pytest.raises(HTTPException) as exc:
        require_active_demo(user)
    assert exc.value.status_code == 401


def test_retry_after_extracted_order_does_not_duplicate_ticket(db, workspace):
    from backend.schemas.tickets import CreateTicketRequest
    from backend.exceptions.tickets import IdempotencyConflictError
    service = TicketsService(TicketsRepository(db), Mock(), Mock())
    customer = workspace[UserRole.CUSTOMER]
    key = uuid4()
    request = CreateTicketRequest(text="Meine Bestellung AB-0042 ist beschädigt angekommen.")
    with patch("backend.services.demo_limits.consume_limit"):
        first = service.create_ticket(request, key, customer)
    first.ticket.order_number = "AB-0042"  # Extracted later by the workflow.
    db.commit()
    repeated = service.create_ticket(request, key, customer)
    assert repeated.created is False
    assert repeated.ticket.id == first.ticket.id
    with pytest.raises(IdempotencyConflictError):
        service.create_ticket(CreateTicketRequest(text=request.text, order_number="AB-0042"), key, customer)


def test_role_switch_only_uses_current_workspace(client, db, workspace):
    previous = app.dependency_overrides.copy()
    sessions = Mock()
    sessions.create_session.return_value = "new-demo-session"
    app.dependency_overrides[get_current_user] = lambda: workspace[UserRole.CUSTOMER]
    app.dependency_overrides[get_sessions_service] = lambda: sessions
    try:
        with patch("backend.routes.demo.DEMO_ENABLED", True):
            response = client.post("/demo/role", json={"role": "support_agent"})
        assert response.status_code == 200
        assert response.json()["id"] == str(workspace[UserRole.SUPPORT_AGENT].id)
        assert "HttpOnly" in response.headers["set-cookie"]
        assert sessions.create_session.call_args.kwargs["ttl"] <= 3600
        assert client.get("/auth/me").json()["id"] == str(workspace[UserRole.CUSTOMER].id)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_demo_start_reset_and_logout(client, db):
    previous = app.dependency_overrides.copy()
    sessions = Mock()
    sessions.create_session.return_value = "demo-session"
    app.dependency_overrides[get_sessions_service] = lambda: sessions
    try:
        with patch("backend.routes.demo.DEMO_ENABLED", True), patch("backend.routes.demo.consume_limit"):
            first = client.post("/demo/start")
            second = client.post("/demo/start")
        assert first.status_code == second.status_code == 200
        assert first.json()["demo_workspace_id"] != second.json()["demo_workspace_id"]
        assert client.post("/auth/logout").status_code == 204
        sessions.delete_session.assert_called_with("demo-session")
        assert "session_id" not in client.cookies
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_demo_disabled_by_default(client):
    with patch("backend.routes.demo.DEMO_ENABLED", False):
        assert client.post("/demo/start").status_code == 404


@pytest.mark.parametrize("approved, expected", [(True, "resolved"), (False, "escalated")])
def test_ticket_to_persisted_workflow_and_approval(client, db, workspace, approved, expected):
    """Real API, SQL and LangGraph checkpoints; only external AI/search mocked."""
    import os
    from sqlalchemy.orm import sessionmaker
    from langgraph.checkpoint.postgres import PostgresSaver
    from backend.schemas.tickets import ReplyDraft
    from backend.jobs import process_ticket

    url = os.environ["TEST_DATABASE_URL"]
    sessions = sessionmaker(bind=db.get_bind(), join_transaction_mode="create_savepoint", expire_on_commit=False)
    previous = app.dependency_overrides.copy()
    identity = [workspace[UserRole.CUSTOMER]]
    app.dependency_overrides[get_current_user] = lambda: identity[0]
    embedding = Mock()
    embedding.encode.return_value.tolist.return_value = [0.1] * 384
    classification = SimpleNamespace(category=SimpleNamespace(value="damaged_goods"), confidence=0.99, order_number=None)
    ticket_id = None
    try:
        with (
            patch("backend.jobs.SessionLocal", sessions),
            patch("backend.services.ticket_processing_service.SessionLocal", sessions),
            patch("backend.jobs.DATABASE_URL", url),
            patch("backend.scripts.resume_ticket_workflow.DATABASE_URL", url),
            patch("backend.jobs.get_embedding_model", return_value=embedding),
            patch("backend.scripts.resume_ticket_workflow.get_embedding_model", return_value=embedding),
            patch("backend.services.ticket_classification_service.TicketClassificationService") as classifier,
            patch("backend.jobs.QdrantClient") as qdrant,
            patch("backend.scripts.resume_ticket_workflow.QdrantClient"),
            patch("backend.workflows.ticket_workflow.generate_reply_draft", return_value=ReplyDraft(reply_text="Bitte senden Sie Fotos der beschädigten Ware.", source_ids=["KB-001"], needs_manual_review=True)),
            patch("backend.services.demo_limits.consume_limit"),
            patch("backend.routes.tickets.job.enqueue") as enqueue,
        ):
            classifier.return_value.classify.return_value = classification
            qdrant.return_value.query_points.return_value.points = [SimpleNamespace(id="KB-001", payload={"text": "Bei Schäden Fotos anfordern.", "source": "KB-001_beschaedigte_ware.md"})]
            key = str(uuid4())
            body = {"order_number": "AB-0042", "text": "Die Ware ist beschädigt angekommen. Kann ich Ersatz bekommen?"}
            created = client.post("/tickets/", json=body, headers={"Idempotency-Key": key})
            assert created.status_code == 200
            from uuid import UUID
            ticket_id = UUID(created.json()["id"])
            # A request retry must not enqueue a second paid workflow.
            repeat = client.post("/tickets/", json=body, headers={"Idempotency-Key": key})
            assert repeat.json()["id"] == str(ticket_id)
            enqueue.assert_called_once()
            process_ticket(ticket_id)
            db.expire_all()
            identity[0] = workspace[UserRole.SUPPORT_AGENT]
            detail = client.get(f"/tickets/ticket/{ticket_id}")
            assert detail.status_code == 200
            assert detail.json()["status"] == "waiting_for_approval"
            # The submitted form order wins even when classification extracts none.
            assert detail.json()["order_number"] == "AB-0042"
            assert detail.json()["knowledge_sources"][0]["id"] == "KB-001"
            result = client.post(f"/tickets/{ticket_id}/approval", json={"approved": approved})
            assert result.status_code == 200
            assert result.json()["status"] == expected
            assert result.json()["approved"] is approved
            assert client.post(f"/tickets/{ticket_id}/approval", json={"approved": not approved}).status_code == 409
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        if ticket_id:
            with PostgresSaver.from_conn_string(url.replace("postgresql+psycopg://", "postgresql://")) as saver:
                saver.delete_thread(str(ticket_id))
