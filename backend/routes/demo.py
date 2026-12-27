from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import (
    DEMO_ENABLED, DEMO_TTL_SECONDS, DEMO_STARTS_PER_HOUR,
    DEMO_GLOBAL_STARTS_PER_HOUR, SESSION_COOKIE_SECURE,
)
from backend.database import get_db
from backend.dependencies.auth import get_current_user, get_sessions_service
from backend.models.users import Users, UserRole
from backend.schemas.users import UserResponse
from backend.services.demo_service import new_demo
from backend.services.sessions_service import SessionsService
from backend.services.demo_limits import consume_limit

router = APIRouter(prefix="/demo", tags=["demo"])


def require_demo_enabled():
    if not DEMO_ENABLED:
        raise HTTPException(status_code=404, detail="Demo-Zugang ist deaktiviert.")


def set_demo_session(response: Response, user: Users, sessions: SessionsService, previous: str | None):
    remaining = max(1, int(DEMO_TTL_SECONDS - (datetime.now(UTC) - user.created_at.replace(tzinfo=UTC)).total_seconds()))
    session_id = sessions.create_session(user.id, ttl=remaining)
    if previous:
        sessions.delete_session(previous)
    response.set_cookie("session_id", session_id, max_age=remaining, httponly=True,
                        secure=SESSION_COOKIE_SECURE, samesite="lax")


@router.get("/config")
def config():
    return {"enabled": DEMO_ENABLED, "expires_in_seconds": DEMO_TTL_SECONDS, "ticket_limit": 10}


@router.post("/start", response_model=UserResponse, dependencies=[Depends(require_demo_enabled)])
def start(
    request: Request, response: Response,
    db: Session = Depends(get_db),
    sessions: SessionsService = Depends(get_sessions_service),
    session_id: str | None = Cookie(default=None),
):
    # Ignore untrusted forwarding headers. With Caddy, this is deliberately a
    # conservative shared proxy limit; the global ceiling always limits spend.
    peer = request.client.host if request.client else "unknown"
    fingerprint = sha256(peer.encode()).hexdigest()
    consume_limit(f"demo:starts:peer:{fingerprint}", DEMO_STARTS_PER_HOUR)
    consume_limit("demo:starts:global", DEMO_GLOBAL_STARTS_PER_HOUR)
    users = new_demo(db)
    db.commit()
    user = users[UserRole.CUSTOMER]
    set_demo_session(response, user, sessions, session_id)
    return user


class SwitchRole(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["customer", "support_agent"]


@router.post("/role", response_model=UserResponse, dependencies=[Depends(require_demo_enabled)])
def switch_role(
    body: SwitchRole, response: Response,
    current: Users = Depends(get_current_user), db: Session = Depends(get_db),
    sessions: SessionsService = Depends(get_sessions_service),
    session_id: str | None = Cookie(default=None),
):
    if current.demo_workspace_id is None:
        raise HTTPException(status_code=403, detail="Nur innerhalb einer Demo verfügbar.")
    user = db.scalar(select(Users).where(
        Users.demo_workspace_id == current.demo_workspace_id,
        Users.user_role == UserRole(body.role),
    ))
    if user is None:
        raise HTTPException(status_code=409, detail="Demo bitte neu starten.")
    set_demo_session(response, user, sessions, session_id)
    return user
