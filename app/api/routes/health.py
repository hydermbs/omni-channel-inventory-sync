from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> JSONResponse:
    try:
        await request.app.state.redis.ping()
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded", "redis": "unreachable"})
    return JSONResponse(content={"status": "ok", "redis": "ok"})
