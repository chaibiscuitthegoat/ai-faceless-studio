import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .storage import create_project, initialize, list_projects

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    yield


app = FastAPI(title="AI Faceless Studio API", version="0.2.0", lifespan=lifespan)
origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class ProjectCreate(BaseModel):
    brief: str = Field(min_length=3, max_length=2000)
    name: str | None = Field(default=None, max_length=80)


@app.get("/health", tags=["system"])
async def health():
    return {"status": "ok", "service": "ai-faceless-studio-api", "version": "0.2.0"}


@app.get("/api", tags=["system"])
async def api_info():
    return {"name": "AI Faceless Studio", "message": "Project API is ready."}


@app.get("/api/projects", tags=["projects"])
async def get_projects():
    return {"projects": list_projects()}


@app.post("/api/projects", status_code=201, tags=["projects"])
async def post_project(payload: ProjectCreate):
    brief = payload.brief.strip()
    if len(brief) < 3:
        raise HTTPException(status_code=422, detail="Please enter a longer project brief.")
    name = (payload.name or brief.splitlines()[0]).strip()[:80] or "Untitled project"
    created_at = datetime.now(timezone.utc).isoformat()
    return {"project": create_project(str(uuid4()), name, brief, created_at)}
