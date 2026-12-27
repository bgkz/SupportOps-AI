from dataclasses import dataclass
from uuid import UUID

from backend.exceptions.tickets import (
    DuplicateIdempotencyKeyError,
    IdempotencyConflictError,
    TicketApprovalConflictError,
    TicketApprovalPermissionError,
    TicketRetrievalError,
)
from backend.jobs import save_ticket_approval
from backend.models.tickets import Tickets, TicketStatus
from backend.models.users import UserRole, Users
from backend.repositories.tickets_repository import TicketsRepository
from backend.schemas.tickets import ApproveTicketRequest, CreateTicketRequest
from backend.scripts.resume_ticket_workflow import resume_ticket_workflow
from backend.services.orders_service import OrdersService
from backend.services.users_service import UsersService


@dataclass(frozen=True)
class TicketCreationResult:
    ticket: Tickets
    created: bool


class TicketsService:
    def __init__(
        self,
        tickets_repository: TicketsRepository,
        users_service: UsersService,
        orders_service: OrdersService,
    ) -> None:
        self.tickets_repo = tickets_repository
        self.users_service = users_service
        self.orders_service = orders_service

    def get_all_tickets(self, current_user: Users) -> list[Tickets]:
        self.tickets_repo.expire_stale(workspace_id=current_user.demo_workspace_id)
        return self.tickets_repo.get_for_workspace(current_user.demo_workspace_id)

    def get_tickets_by_user(self, user_id: UUID) -> list[Tickets]:
        self.tickets_repo.expire_stale(user_id=user_id)
        return self.tickets_repo.get_by_user_id(user_id=user_id)

    def get_visible_ticket(self, ticket_id: UUID, current_user: Users) -> Tickets:
        ticket = self.get_ticket(ticket_id)
        self.assert_visible(ticket, current_user)
        self.tickets_repo.expire_stale(user_id=ticket.user_id)
        return ticket

    def assert_visible(self, ticket: Tickets, current_user: Users) -> None:
        owner = self.users_service.get_user(ticket.user_id)
        if owner.demo_workspace_id != current_user.demo_workspace_id:
            raise TicketApprovalPermissionError("Access denied")

    def approve_ticket(
        self,
        ticket_id: UUID,
        approve_ticket_request: ApproveTicketRequest,
        current_user: Users,
    ):
        if current_user.user_role is not UserRole.SUPPORT_AGENT:
            raise TicketApprovalPermissionError(
                "You do not have permission to approve or reject this ticket."
            )

        ticket = self.get_ticket(ticket_id=ticket_id)
        self.assert_visible(ticket, current_user)
        if ticket.approved is not None:
            if ticket.approved != approve_ticket_request.approved:
                raise TicketApprovalConflictError(
                    "A different approval decision has already been recorded."
                )
            return ticket

        if ticket.status != TicketStatus.WAITING_FOR_APPROVAL:
            raise TicketApprovalConflictError("This ticket is not awaiting approval.")

        if ticket.reply_draft is None:
            raise TicketApprovalConflictError(
                "This ticket has no reply draft to review."
            )

        result = resume_ticket_workflow(
            ticket_id=ticket_id,
            approved=approve_ticket_request.approved,
        )

        return save_ticket_approval(
            ticket_id=ticket_id,
            approved=result["approved"],
        )

    def get_ticket(self, ticket_id) -> Tickets:
        ticket = self.tickets_repo.get_ticket(ticket_id=ticket_id)
        if ticket is None:
            raise TicketRetrievalError(f"Ticket {ticket_id} not found")
        return ticket

    def _get_existing_ticket(
        self,
        user_id: UUID,
        idempotency_key: UUID,
        request: CreateTicketRequest,
    ) -> Tickets | None:
        ticket = self.tickets_repo.get_by_idempotency_key(
            user_id=user_id,
            idempotency_key=idempotency_key,
        )

        if ticket is None:
            return None

        if ticket.text != request.text or ticket.submitted_order_number != (
            request.order_number or None
        ):
            raise IdempotencyConflictError(
                "Idempotency key already used with a different request"
            )

        return ticket

    def create_ticket(
        self,
        create_ticket_request: CreateTicketRequest,
        idempotency_key: UUID,
        current_user: Users,
    ) -> TicketCreationResult:
        existing_ticket = self._get_existing_ticket(
            user_id=current_user.id,
            idempotency_key=idempotency_key,
            request=create_ticket_request,
        )

        if existing_ticket is not None:
            return TicketCreationResult(existing_ticket, created=False)

        if current_user.demo_workspace_id is not None:
            from backend.config import DEMO_TICKET_LIMIT, DEMO_GLOBAL_TICKETS_PER_HOUR
            from backend.services.demo_limits import consume_limit
            consume_limit(f"demo:tickets:{current_user.demo_workspace_id}", DEMO_TICKET_LIMIT)
            consume_limit("demo:tickets:global", DEMO_GLOBAL_TICKETS_PER_HOUR)

        if create_ticket_request.order_number:
            self.orders_service.get_order_for_user(
                user_id=current_user.id, order_number=create_ticket_request.order_number
            )

        try:
            ticket = self.tickets_repo.add(Tickets(
                user_id=current_user.id,
                text=create_ticket_request.text,
                idempotency_key=idempotency_key,
                order_number=create_ticket_request.order_number or None,
                submitted_order_number=create_ticket_request.order_number or None,
            ))
            return TicketCreationResult(ticket, created=True)
        except DuplicateIdempotencyKeyError:
            # A concurrent request may have committed between lookup and insert.
            existing = self._get_existing_ticket(current_user.id, idempotency_key, create_ticket_request)
            if existing is None:
                raise
            return TicketCreationResult(existing, created=False)
