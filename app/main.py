from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import health, sync
from app.config import get_settings
from app.core.exceptions import SyncEngineError
from app.core.redis import create_redis
from app.core.scripts import RedisScripts


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.redis = create_redis(settings)
    app.state.scripts = RedisScripts(app.state.redis)
    try:
        yield
    finally:
        await app.state.redis.aclose()
#main

def create_app() -> FastAPI:
    app = FastAPI(title="Omnichannel Inventory Sync Engine", version="1.0.0", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(sync.router)

    @app.exception_handler(SyncEngineError)
    async def _handle_domain_error(_request: Request, exc: SyncEngineError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"code": exc.code, "detail": str(exc)})

    return app


app = create_app()
