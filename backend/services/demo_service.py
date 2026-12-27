"""Synthetic, per-visitor demo data. Never modifies regular accounts."""
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4, uuid5

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.config import DEMO_ENABLED, DEMO_TTL_SECONDS
from backend.models.email_verification_tokens import EmailVerificationTokens
from backend.models.orders import Orders, OrderStatus
from backend.models.tickets import Tickets
from backend.models.users import Users, UserRole
from backend.security.passwords import hash_password

SEED_WORKSPACE_ID = UUID("53a639c1-047e-4203-88f2-a9ef89380d13")


def seed_demo(db: Session, workspace_id: UUID) -> dict[UserRole, Users]:
    """Idempotent for a workspace; random, undisclosed passwords prevent login."""
    users = {}
    for role in (UserRole.CUSTOMER, UserRole.SUPPORT_AGENT):
        user_id = uuid5(workspace_id, role.value)
        user = db.get(Users, user_id)
        if user is None:
            user = Users(
                id=user_id,
                demo_workspace_id=workspace_id,
                email=f"demo-{role.value.replace('_', '-')}-{workspace_id.hex}@example.com",
                user_role=role,
                hashed_password=hash_password(secrets.token_urlsafe(32)),
                email_verified_at=datetime.now(UTC).replace(tzinfo=None),
            )
            db.add(user)
        elif user.demo_workspace_id != workspace_id or user.user_role != role:
            raise RuntimeError("Demo seed conflicts with an existing account.")
        users[role] = user
    db.flush()
    customer = users[UserRole.CUSTOMER]
    for number, status in (
        ("AB-0042", OrderStatus.DELIVERED),
        ("AB-0043", OrderStatus.SHIPPED),
        ("AB-0044", OrderStatus.PROCESSING),
    ):
        order_id = uuid5(workspace_id, number)
        if db.get(Orders, order_id) is None:
            db.add(Orders(id=order_id, user_id=customer.id, order_number=number, status=status))
    db.flush()
    return users


def require_active_demo(user: Users) -> None:
    if user.demo_workspace_id is None:
        return
    if not DEMO_ENABLED:
        raise HTTPException(status_code=401, detail="Demo-Zugang ist deaktiviert.")
    created = user.created_at.replace(tzinfo=UTC)
    if datetime.now(UTC) >= created + timedelta(seconds=DEMO_TTL_SECONDS):
        raise HTTPException(status_code=401, detail="Die Demo ist abgelaufen. Bitte neu starten.")


def cleanup_expired_demos(db: Session) -> int:
    """Delete only expired demo users and their data, including graph checkpoints.

    Run on a schedule. The grace period lets queued/active jobs finish first.
    """
    cutoff = (datetime.now(UTC) - timedelta(seconds=DEMO_TTL_SECONDS + 600)).replace(tzinfo=None)
    user_ids = list(db.scalars(select(Users.id).where(
        Users.demo_workspace_id.is_not(None), Users.created_at < cutoff,
    )))
    if not user_ids:
        return 0
    ticket_ids = list(db.scalars(select(Tickets.id).where(Tickets.user_id.in_(user_ids))))
    # Checkpointer tables may not exist before the first workflow run.
    from sqlalchemy import inspect, text
    tables = set(inspect(db.connection()).get_table_names())
    for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
        if table in tables:
            for ticket_id in ticket_ids:
                db.execute(text(f"DELETE FROM {table} WHERE thread_id = :thread_id"), {"thread_id": str(ticket_id)})
    db.execute(delete(Tickets).where(Tickets.user_id.in_(user_ids)))
    db.execute(delete(Orders).where(Orders.user_id.in_(user_ids)))
    db.execute(delete(EmailVerificationTokens).where(EmailVerificationTokens.user_id.in_(user_ids)))
    db.execute(delete(Users).where(Users.id.in_(user_ids)))
    return len(user_ids)


def new_demo(db: Session) -> dict[UserRole, Users]:
    return seed_demo(db, uuid4())
