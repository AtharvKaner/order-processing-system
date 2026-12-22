from fastapi import Depends, FastAPI, HTTPException, status
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.redis_client import get_redis_client
from app.db.session import get_db
from app.routers import inventory_router, orders_router

app = FastAPI(
    title="Order Processing & Notification System",
    version="0.1.0",
)

app.include_router(inventory_router)
app.include_router(orders_router)


@app.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Verify that the API is running and can connect to PostgreSQL and Redis."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed",
        ) from exc

    try:
        if not get_redis_client().ping():
            raise RedisError("Redis ping returned False")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis connection failed",
        ) from exc

    return {"status": "ok", "database": "connected", "redis": "connected"}

