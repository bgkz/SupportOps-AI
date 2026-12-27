from uuid import UUID

from psycopg.errors import ForeignKeyViolation, NotNullViolation, UniqueViolation
from datetime import UTC, datetime, timedelta
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.exceptions.tickets import (
    DuplicateIdempotencyKeyError,
    TicketCreationError,
    TicketRetrievalError,
)
from backend.exceptions.users import UserNotFoundError
from backend.models.tickets import Tickets, TicketStatus
from backend.models.users import Users


class TicketsRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self) -> list[Tickets]:
        try:
            return list(
                self.db.scalars(
                    select(Tickets).order_by(Tickets.created_at.desc())
                ).all()
            )
        except SQLAlchemyError as error:
            raise TicketRetrievalError("Tickets could not be retrieved") from error

    def get_for_workspace(self, workspace_id: UUID | None) -> list[Tickets]:
        return list(self.db.scalars(
            select(Tickets).join(Users, Tickets.user_id == Users.id)
            .where(Users.demo_workspace_id == workspace_id)
            .order_by(Tickets.created_at.desc())
        ))

    def expire_stale(self, user_id: UUID | None = None, workspace_id: UUID | None = None) -> None:
        # RQ hard timeouts/worker restarts can bypass Python error handlers.
        # 10 minutes exceeds the 300-second job timeout, including startup.
        cutoff = (datetime.now(UTC) - timedelta(minutes=10)).replace(tzinfo=None)
        self.db.execute(update(Tickets).where(
            Tickets.user_id == user_id if user_id else Tickets.user_id.in_(
                select(Users.id).where(Users.demo_workspace_id == workspace_id)
            ),
            Tickets.status.in_([TicketStatus.PENDING, TicketStatus.PROCESSING]),
            Tickets.updated_at < cutoff,
        ).values(status=TicketStatus.FAILED, review_reason="processing_timeout"))
        self.db.commit()

    def get_by_user_id(self, user_id: UUID) -> list[Tickets]:
        try:
            statement = (
                select(Tickets)
                .where(Tickets.user_id == user_id)
                .order_by(Tickets.created_at.desc())
            )
            return list(self.db.execute(statement=statement).scalars().all())
        except SQLAlchemyError as error:
            raise TicketRetrievalError("Tickets could not be retrieved") from error

    def get_ticket(self, ticket_id: UUID) -> Tickets | None:
        try:
            return self.db.get(Tickets, ticket_id)
        except SQLAlchemyError as error:
            self.db.rollback()
            raise TicketRetrievalError("Ticket could not be retrieved") from error

    def get_by_idempotency_key(
        self, user_id: UUID, idempotency_key: UUID
    ) -> Tickets | None:
        statement = select(Tickets).where(
            Tickets.user_id == user_id,
            Tickets.idempotency_key == idempotency_key,
        )

        try:
            return self.db.execute(statement).scalar_one_or_none()
        except SQLAlchemyError as error:
            self.db.rollback()
            raise TicketRetrievalError("Ticket could not be retrieved") from error

    def add(self, ticket: Tickets) -> Tickets:
        try:
            self.db.add(ticket)
            self.db.flush()
            self.db.refresh(ticket)
            self.db.commit()
            return ticket
        except IntegrityError as error:
            self.db.rollback()
            if (
                isinstance(error.orig, UniqueViolation)
                and error.orig.diag.constraint_name
                == "uq_tickets_user_id_idempotency_key"
            ):
                raise DuplicateIdempotencyKeyError(
                    "Idempotency key already exists for this user"
                ) from error
            if (
                isinstance(error.orig, ForeignKeyViolation)
                and error.orig.diag.constraint_name == "tickets_user_id_fkey"
            ):
                raise UserNotFoundError("User not found") from error
            if isinstance(error.orig, NotNullViolation):
                raise TicketCreationError(
                    "Required ticket fields are missing"
                ) from error
            raise TicketCreationError("Ticket could not be created") from error
        except SQLAlchemyError as error:
            self.db.rollback()
            raise TicketCreationError("Ticket could not be created") from error
