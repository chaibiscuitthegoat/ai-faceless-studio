import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .director import create_plan
from .image_studio import ImageProviderNotConfigured, generate_image
from .storage import create_project, initialize, list_projects

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    yield


app = FastAPI(title="AI Faceless Studio API", version="0.3.0", lifespan=lifespan)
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
    return {"status": "ok", "service": "ai-faceless-studio-api", "version": "0.3.0"}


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


class ImageRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=2000)
    size: str = Field(default="1024x1024", pattern="^(1024x1024|1024x1536|1536x1024)$")


@app.post("/api/image/generate", tags=["image-studio"])
async def image_generate(payload: ImageRequest):
    try:
        image_url, provider = await generate_image(payload.prompt.strip(), payload.size)
        return {"image_url": image_url, "provider": provider}
    except ImageProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Image generation is not configured yet. Add IMAGE_API_BASE_URL, IMAGE_API_KEY, and IMAGE_MODEL to the API server environment.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The image provider could not complete the request. Check provider configuration and try again.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The image provider returned an unsupported response.") from exc


class PlanRequest(BaseModel):
    brief: str = Field(min_length=3, max_length=4000)


@app.post("/api/director/plan", tags=["ai-director"])
async def director_plan(payload: PlanRequest):
    try:
        plan, provider = await create_plan(payload.brief.strip())
        return {"plan": plan, "provider": provider}
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The configured AI provider could not complete the plan. Check provider settings and try again.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The AI provider returned an invalid plan. Please try again.") from exc
