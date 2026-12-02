"""
main.py - FastAPI Application Entry Point for AMS Ticket Intelligence Assistant (Updated).
"""

import os
import sys
import hashlib
from pathlib import Path

_source_root = Path(__file__).resolve().parent
_revision = hashlib.sha256()
for _relative in (
    "main.py", "services/chat_service.py", "services/chat_orchestrator.py",
    "services/read_only_planner.py", "services/conversation_store.py",
):
    _source = _source_root / _relative
    if _source.exists():
        _revision.update(_source.read_bytes())
BUILD_ID = _revision.hexdigest()[:12]

# Load environment variables from web.config before anything else initializes
try:
    from pyi_env_hook import load_from_web_config
    load_from_web_config(override=True)
except Exception:
    pass

import multiprocessing
from datetime import datetime, timezone
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from routers import auth_router, chat_router, tickets_router, sla_router
from services.sla_scheduler import sla_scheduler_instance
from services.similar_ticket_sync import similarity_sync_worker
from run_scheduler import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Setup logging to ensure logs/sla_monitor.log file handler is active
    setup_logging()
    # Startup: start SLA Background Scheduler non-blockingly on the event loop
    await sla_scheduler_instance.start()
    try:
        await similarity_sync_worker.start()
        yield
    finally:
        await similarity_sync_worker.stop()
        await sla_scheduler_instance.stop()


app = FastAPI(
    title="AMS AI Ticket Intelligence API",
    description=(
        "Production-ready FastAPI backend for Neovatic AMS Ticket Intelligence System. "
        "Allows frontend applications to query tickets using natural language LLM intelligence, "
        "manage tickets, route assignment groups using Bearer token authentication, "
        "and monitor SLAs with automated reminders."
    ),
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan
)

# Enable CORS for all frontend integrations (React, Vue, Next.js, Mobile, etc.)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Frontend static directory for LLM testing UI
if os.path.isdir("frontend"):
    app.mount("/frontend", StaticFiles(directory="frontend", html=True), name="frontend")

# Register Routers
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(tickets_router)
app.include_router(sla_router)



@app.get("/health", tags=["System"], summary="API Health Check")
def health_check():
    """Returns the operational health status of the API."""
    return {
        "status": "healthy",
        "service": "AMS AI Ticket Intelligence API",
        "version": "2.0.0",
        "build_id": BUILD_ID,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/", tags=["System"], summary="API Root / Overview")
def root():
    """Returns API overview and documentation endpoints."""
    return {
        "message": "Welcome to Neovatic AMS Ticket Intelligence API",
        "frontend": "/frontend",
        "docs": "/docs",
        "redoc": "/redoc",
        "endpoints": {
            "chat": "POST /api/chat",
            "auth_login": "POST /api/auth/login",
            "tickets_list": "GET /api/tickets",
            "tickets_status": "GET /api/tickets/status",
            "ticket_create": "POST /api/tickets/create",
            "groups": "GET /api/groups",
            "route_module": "POST /api/route-module",
            "health": "GET /health"
        }
    }


import argparse

if __name__ == "__main__":
    multiprocessing.freeze_support()

    parser = argparse.ArgumentParser(description="AMS AI Ticket Intelligence Backend API")
    parser.add_argument("--port", "-p", type=int, default=None, help="Port to listen on")
    parser.add_argument("--host", type=str, default=None, help="Host interface IP to bind")
    args, _ = parser.parse_known_args()

    # Read IIS and Environment variables
    iis_port = os.getenv("HTTP_PLATFORM_PORT")
    env_port = os.getenv("PORT")

    # Validate that iis_port is a valid integer (IIS replaces %HTTP_PLATFORM_PORT% with an actual numeric port)
    valid_iis_port = None
    if iis_port and iis_port.strip().isdigit():
        valid_iis_port = int(iis_port.strip())

    # Validate env_port is a valid integer
    valid_env_port = None
    if env_port and str(env_port).strip().isdigit():
        valid_env_port = int(str(env_port).strip())

    # Priority: CLI argument > IIS dynamic port > PORT environment variable (web.config / .env) > Default (8000)
    if args.port:
        port = args.port
    elif valid_iis_port:
        port = valid_iis_port
    elif valid_env_port:
        port = valid_env_port
    else:
        port = 8000

    # Host binding priority: CLI arg > HOST env var (web.config) > (127.0.0.1 if IIS dynamic port else 0.0.0.0)
    env_host = os.getenv("HOST")
    if args.host:
        host = args.host
    elif env_host:
        host = env_host
    elif valid_iis_port:
        host = "127.0.0.1"
    else:
        host = "0.0.0.0"

    host = str(host).strip().rstrip("/").strip()

    print(f"Starting AMS AI Backend on {host}:{port} (IIS/Manual Port Mode)...")

    if getattr(sys, "frozen", False):
        # When running as a PyInstaller compiled binary, pass app directly and disable reload
        uvicorn.run(app, host=host, port=port)
    else:
        uvicorn.run("main:app", host=host, port=port, reload=True, reload_dirs=["."])

