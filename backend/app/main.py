import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api.v1.analytics import router as analytics_router
from .api.v1.global_indicators import router as global_router
from .api.v1.national_indicators import router as national_router

app = FastAPI(title="DeshLens API")
app.include_router(analytics_router)
app.include_router(global_router)
app.include_router(national_router)


@app.exception_handler(psycopg.Error)
async def handle_database_error(
    request: Request,
    error: psycopg.Error,
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Analytics database is unavailable."},
    )
