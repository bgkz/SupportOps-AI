from fastapi import HTTPException
from backend.redis_queue import redis_connection


def consume_limit(key: str, limit: int, ttl: int = 3600) -> None:
    count = redis_connection.eval(
        "local n = redis.call('INCR', KEYS[1]); "
        "if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end; return n",
        1, key, ttl,
    )
    if count > limit:
        raise HTTPException(status_code=429, detail="Demo-Limit erreicht. Bitte später erneut versuchen.", headers={"Retry-After": str(ttl)})
