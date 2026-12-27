from __future__ import annotations

import logging
from functools import lru_cache
from typing import TYPE_CHECKING
from uuid import UUID

from qdrant_client import QdrantClient

from backend.config import (
    DATABASE_URL,
    QDRANT_CLIENT_URL,
)
from backend.database import SessionLocal
from backend.exceptions.tickets import TicketApprovalConflictError, TicketRetrievalError
from backend.models.tickets import TicketCategories, Tickets, TicketStatus
from backend.models.users import Users  # noqa: F401

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )


def get_ticket(ticket_id: UUID) -> Tickets:
    with SessionLocal.begin() as db:
        ticket = db.get(Tickets, ticket_id)
        if ticket is None:
            raise TicketRetrievalError(f"Ticket {ticket_id} wurde nicht gefunden.")
        return ticket


def save_workflow_result(ticket: Tickets) -> Tickets:
    with SessionLocal.begin() as db:
        stored = db.get(Tickets, ticket.id, with_for_update=True)
        if stored is None:
            raise TicketRetrievalError(f"Ticket {ticket.id} wurde nicht gefunden.")
        if stored.status not in (TicketStatus.PENDING, TicketStatus.PROCESSING):
            return stored
        for field in (
            "category",
            "status",
            "order_number",
            "reply_draft",
            "knowledge_sources",
            "review_reason",
        ):
            setattr(stored, field, getattr(ticket, field))
        return stored


def claim_ticket(ticket_id: UUID) -> Tickets | None:
    with SessionLocal.begin() as db:
        ticket = db.get(Tickets, ticket_id, with_for_update=True)
        if ticket is None or ticket.status != TicketStatus.PENDING:
            return None
        ticket.status = TicketStatus.PROCESSING
        return ticket


def mark_ticket_failed(ticket_id: UUID, reason: str = "processing_failed") -> None:
    with SessionLocal.begin() as db:
        ticket = db.get(Tickets, ticket_id, with_for_update=True)
        if ticket and ticket.status in (TicketStatus.PENDING, TicketStatus.PROCESSING):
            ticket.status = TicketStatus.FAILED
            ticket.review_reason = reason


def save_ticket_approval(ticket_id: UUID, approved: bool) -> Tickets:
    with SessionLocal.begin() as db:
        ticket = db.get(Tickets, ticket_id, with_for_update=True)

        if ticket is None:
            raise TicketRetrievalError(f"Ticket {ticket_id} wurde nicht gefunden.")

        if ticket.approved is not None:
            if ticket.approved != approved:
                raise TicketApprovalConflictError(
                    "A different approval decision has already been recorded."
                )
            return ticket

        if ticket.status != TicketStatus.WAITING_FOR_APPROVAL:
            raise TicketApprovalConflictError("Das Ticket wartet nicht auf Freigabe.")

        if ticket.reply_draft is None:
            raise TicketApprovalConflictError("Es gibt keinen Antwortentwurf zur Freigabe.")

        ticket.approved = approved

        ticket.status = TicketStatus.RESOLVED if approved else TicketStatus.ESCALATED
        ticket.review_reason = "draft_approved" if approved else "draft_rejected"
        # updated_at is database-generated on UPDATE. Load it before detaching
        # the object so FastAPI can serialize the successful decision.
        db.flush()
        db.refresh(ticket)
        return ticket


def process_ticket(ticket_id: UUID) -> None:
    ticket = get_ticket(ticket_id)
    if ticket.status != TicketStatus.PENDING:
        return
    ticket = claim_ticket(ticket_id)
    if ticket is None:
        return
    client = None
    postgres_url = DATABASE_URL.replace(
        "postgresql+psycopg://",
        "postgresql://",
        1,
    )
    try:
        client = QdrantClient(url=QDRANT_CLIENT_URL)
        from langgraph.checkpoint.postgres import PostgresSaver

        with PostgresSaver.from_conn_string(postgres_url) as checkpointer:
            checkpointer.setup()
            from backend.services.ticket_classification_service import (
                TicketClassificationService,
            )
            from backend.workflows.ticket_workflow import TicketWorkflow

            workflow = TicketWorkflow(
                ticket_classification_service=TicketClassificationService(),
                sentence_transformer_model=get_embedding_model(),
                qdrant_client=client,
                checkpointer=checkpointer,
            )
            result = workflow.start(ticket)
        ticket.category = TicketCategories(result["category"])
        ticket.status = TicketStatus(result["status"])
        ticket.order_number = result["order_number"]
        ticket.reply_draft = result["reply_draft"]
        ticket.knowledge_sources = result["sources"]
        ticket.review_reason = result["review_reason"]
        ticket.approved = result["approved"]
        save_workflow_result(ticket)
    except Exception:
        logger.exception("Ticket processing failed: %s", ticket_id)
        mark_ticket_failed(ticket_id)
        raise
    finally:
        if client is not None:
            client.close()
