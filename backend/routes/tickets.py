from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status

from backend.dependencies.auth import get_current_user
from backend.dependencies.tickets import get_tickets_service
from backend.exceptions.orders import OrderNotFoundError, OrderRetrievalError
from backend.exceptions.tickets import (
    IdempotencyConflictError,
    TicketApprovalConflictError,
    TicketApprovalPermissionError,
    TicketRetrievalError,
)
from backend.exceptions.users import UserNotFoundError
from backend.jobs import mark_ticket_failed, process_ticket
from backend.models.users import UserRole, Users
from backend.schemas.tickets import (
    ApproveTicketRequest,
    CreateTicketRequest,
    TicketResponse,
)
from backend.services.tickets_service import TicketsService
from backend.worker import job

router = APIRouter(
    prefix="/tickets",
)


@router.get("/user/{user_id}", status_code=status.HTTP_200_OK)
def get_user_tickets(
    user_id: UUID,
    current_user: Users = Depends(get_current_user),  # noqa: B008
    tickets_service: TicketsService = Depends(get_tickets_service),  # noqa: B008
):
    try:
        if user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )
        return tickets_service.get_tickets_by_user(user_id=user_id)
    except TicketRetrievalError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(error)
        )


@router.post(
    "/{ticket_id}/approval",
    status_code=status.HTTP_200_OK,
    response_model=TicketResponse,
)
def approve_ticket(
    ticket_id: UUID,
    approve_ticket_request: ApproveTicketRequest,
    tickets_service: TicketsService = Depends(get_tickets_service),  # noqa: B008
    current_user: Users = Depends(get_current_user),  # noqa: B008
):
    try:
        if current_user.user_role is not UserRole.SUPPORT_AGENT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied",
            )

        return tickets_service.approve_ticket(
            ticket_id=ticket_id,
            approve_ticket_request=approve_ticket_request,
            current_user=current_user,
        )
    except UserNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except TicketApprovalPermissionError as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        ) from error
    except TicketRetrievalError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(error),
        ) from error
    except TicketApprovalConflictError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error


@router.get(
    "/ticket/{ticket_id}", status_code=status.HTTP_200_OK, response_model=TicketResponse
)
def get_ticket(
    ticket_id: UUID,
    tickets_service: TicketsService = Depends(get_tickets_service),  # noqa: B008
    current_user: Users = Depends(get_current_user),  # noqa: B008
):

    if current_user.user_role is not UserRole.SUPPORT_AGENT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    try:
        return tickets_service.get_visible_ticket(ticket_id=ticket_id, current_user=current_user)

    except TicketApprovalPermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error

    except TicketRetrievalError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(error),
        ) from error


@router.post("/")
def create_ticket(
    create_ticket_request: CreateTicketRequest,
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
    tickets_service: TicketsService = Depends(get_tickets_service),  # noqa: B008,
    current_user: Users = Depends(get_current_user),  # noqa: B008
):

    try:
        if current_user.user_role is not UserRole.CUSTOMER:
            raise HTTPException(status_code=403, detail="Only customers can create tickets.")
        result = tickets_service.create_ticket(
            create_ticket_request, idempotency_key, current_user
        )

        if result.created:
            try:
                job.enqueue(process_ticket, result.ticket.id, job_id=str(result.ticket.id))
            except Exception:
                # Ticket was committed before enqueue; expose the failure rather
                # than leaving the user waiting forever or duplicating the job.
                mark_ticket_failed(result.ticket.id, "queue_unavailable")
                raise HTTPException(status_code=503, detail="Verarbeitung derzeit nicht verfügbar. Das Ticket wurde als fehlgeschlagen gespeichert.")
        return result.ticket

    except IdempotencyConflictError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))

    except OrderRetrievalError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(error)
        )
    except OrderNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))


@router.get("/")
def get_tickets(
    tickets_service: TicketsService = Depends(get_tickets_service),  # noqa: B008
    current_user: Users = Depends(get_current_user),  # noqa: B008
):
    try:
        if current_user.user_role is not UserRole.SUPPORT_AGENT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied",
            )

        return tickets_service.get_all_tickets(current_user=current_user)
    except TicketRetrievalError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(error)
        )
