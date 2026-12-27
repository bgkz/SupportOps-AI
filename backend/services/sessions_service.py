import json
import secrets
from uuid import UUID

from redis import Redis


class SessionsService:
    def __init__(self, redis_connection: Redis):
        self.redis = redis_connection

    def create_session(self, user_id: UUID, ttl: int = 86400) -> str:
        session_id = secrets.token_hex(32)

        self.redis.setex(
            name=f"session:{session_id}",
            time=ttl,
            value=json.dumps({"user_id": str(user_id)}),
        )

        return session_id

    def get_session(self, session_id: str) -> dict | None:
        data = self.redis.get(f"session:{session_id}")

        if data is None:
            return None

        return json.loads(data)

    def delete_session(self, session_id: str) -> None:
        self.redis.delete(f"session:{session_id}")
