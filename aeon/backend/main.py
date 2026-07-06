from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from api import design, impact, cofailure, failures, memory, integrations, ingest, jira, chat


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Aeon (automotive product engineering) backend started")
    yield


app = FastAPI(
    title="Aeon Automotive API",
    description="Predictive engineering intelligence at the design stage — historical failures, warranty RCA, and simulation outputs for thermal management & powertrain",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "aeon-automotive"}


@app.get("/pms", response_class=HTMLResponse)
async def pms_console():
    """Demo stand-in for the external problem-management system (KPM-style).
    Served on the backend port so it reads as a separate application; its
    form POSTs to /api/ingest/claim like a real integration would."""
    return (Path(__file__).parent / "pms_console.html").read_text(encoding="utf-8")


app.include_router(design.router, prefix="/api")
app.include_router(impact.router, prefix="/api")
app.include_router(cofailure.router, prefix="/api")
app.include_router(failures.router, prefix="/api")
app.include_router(memory.router, prefix="/api")
app.include_router(integrations.router, prefix="/api")
app.include_router(ingest.router, prefix="/api")
app.include_router(jira.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
