"""FastAPI application factory, error handler, CORS, and static SPA mounting."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from bondengine import __version__
from bondengine.api.routes import router
from bondengine.errors import BondEngineError

WEB_DIST_DIR = Path(__file__).resolve().parent.parent.parent / "web" / "dist"


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Yubi High-Precision Bond Pricing Engine",
        version=__version__,
        description="Deterministic Decimal/Fraction bond pricing, risk, curves, elasticity, and batch API.",
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(BondEngineError)
    async def bond_engine_error_handler(_: Request, exc: BondEngineError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    app.include_router(router)

    if WEB_DIST_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(WEB_DIST_DIR), html=True), name="web")

    return app


app = create_app()
