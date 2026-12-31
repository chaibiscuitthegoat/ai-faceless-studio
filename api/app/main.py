import os
import hmac
import json
import asyncio
import tempfile
import base64
import binascii
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, HttpUrl

from .auth import require_user
from .game_studio import router as game_studio_router
from . import entitlements
from . import youtube_integration as youtube
from . import youtube_monitoring
from . import youtube_insights
from . import youtube_brain
from . import youtube_content
from .director import create_plan
from .story_studio import generate_story
from .clipping_studio import ClipProcessingError, probe_video, render_clip
from .chat_studio import provider_status as chat_provider_status, reply as chat_reply

from .character_studio import create_character_profile, create_world_profile
from .audio_studio import create_audio_plan
from .audio_provider import AudioProviderNotConfigured, audio_provider_status, create_srt, synthesize_speech
from .animation_studio import create_animation_plan
from .video_provider_router import VideoProviderNotConfigured, create_video_task, get_video_task, video_provider_status, selected_video_provider
from .image_studio import ImageProviderNotConfigured, generate_image
from .media_storage import MediaStorageNotConfigured, create_download_url, delete_object, download_bytes, storage_status, upload_bytes
from .storage import create_chat_conversation, list_chat_conversations, get_chat_conversation, list_chat_messages, add_chat_message, update_chat_title, delete_chat_conversation, asset_library_stats, create_asset, create_asset_folder, create_project, create_story_document, list_story_documents, get_story_document, delete_asset, delete_asset_folder, delete_project, get_asset, get_project, initialize, list_asset_folders, list_assets, list_projects, save_project_reference, update_asset, update_asset_folder, update_assets_bulk, update_project, get_production_board, save_production_board, create_auto_job, get_auto_job, list_auto_jobs, update_auto_job, claim_next_auto_job, request_auto_job_cancel, recover_stale_auto_jobs, get_owner_operations_summary, record_worker_heartbeat, list_owner_auto_incidents, review_auto_incident, get_owner_auto_analytics, register_video_provider_task, owns_video_provider_task, connect

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


async def _auto_job_worker(worker_id: str):
    # Keep embedded and dedicated workers on the same lease-renewal and
    # cancellation path. This prevents long jobs from silently outliving
    # their durable queue ownership when the API hosts its worker.
    from .worker import worker_loop

    stop = asyncio.Event()
    await worker_loop(stop, worker_id)


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    entitlements.initialize()
    embedded_worker_enabled = os.getenv("AUTO_STUDIO_EMBEDDED_WORKER", "true").strip().lower() == "true"
    worker = None
    if embedded_worker_enabled:
        recover_stale_auto_jobs()
        worker = asyncio.create_task(_auto_job_worker(str(uuid4())))
    try:
        yield
    finally:
        if worker is not None:
            worker.cancel()
            try:
                await worker
            except asyncio.CancelledError:
                pass


app = FastAPI(title="AI Faceless Studio API", version="0.3.0", lifespan=lifespan)
app.include_router(game_studio_router)
origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


class ProjectCreate(BaseModel):
    brief: str = Field(min_length=3, max_length=2000)
    name: str | None = Field(default=None, max_length=80)


@app.get("/health", tags=["system"])
async def health():
    return {"status": "ok", "service": "ai-faceless-studio-api", "version": "0.3.0"}


@app.get("/health/live", tags=["system"])
async def health_live():
    return {"status": "ok", "service": "ai-faceless-studio-api"}


@app.get("/health/ready", tags=["system"])
async def health_ready():
    checks = {"database": False, "authentication": bool(os.getenv("SUPABASE_URL", "").strip()),
              "ai_provider": bool(chat_provider_status().get("configured")),
              "private_media_storage": bool(storage_status().get("configured"))}
    try:
        with connect() as db:
            db.execute("SELECT 1").fetchone()
        checks["database"] = True
    except Exception:
        checks["database"] = False
    try:
        video_status = video_provider_status()
    except (ValueError, RuntimeError):
        video_status = {"status": "misconfigured"}
    critical = checks["database"] and checks["authentication"]
    status = "ready" if critical else "not_ready"
    return JSONResponse(
        status_code=200 if critical else 503,
        content={"status": status, "service": "ai-faceless-studio-api",
                 "checks": checks,
                 "optional_services": {"video": video_status,
                                       "audio": audio_provider_status()},
                 "note": "Provider and storage checks expose readiness only, never credentials. Optional generation services may remain disabled until the account owner configures them."}
    )


@app.get("/api", tags=["system"])
async def api_info():
    return {"name": "AI Faceless Studio", "message": "Project API is ready."}



@app.get("/api/chat/status", tags=["chat-studio"])
async def get_chat_status():
    return chat_provider_status()


class ChatConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=80)


class ChatMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=12000)


@app.get("/api/chat/conversations", tags=["chat-studio"])
async def get_chat_conversations(user: dict = Depends(require_user)):
    return {"conversations": list_chat_conversations(user["sub"])}


@app.post("/api/chat/conversations", status_code=201, tags=["chat-studio"])
async def post_chat_conversation(payload: ChatConversationCreate, user: dict = Depends(require_user)):
    now = datetime.now(timezone.utc).isoformat()
    conversation = create_chat_conversation(str(uuid4()), user["sub"], payload.title.strip() or "New conversation", now)
    return {"conversation": conversation, "messages": []}


@app.get("/api/chat/conversations/{conversation_id}", tags=["chat-studio"])
async def get_chat_conversation_detail(conversation_id: str, user: dict = Depends(require_user)):
    conversation = get_chat_conversation(conversation_id, user["sub"])
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation": conversation, "messages": list_chat_messages(conversation_id, user["sub"])}


@app.post("/api/chat/conversations/{conversation_id}/messages", tags=["chat-studio"])
async def post_chat_message(conversation_id: str, payload: ChatMessageCreate, user: dict = Depends(require_user)):
    conversation = get_chat_conversation(conversation_id, user["sub"])
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=422, detail="Message cannot be empty.")
    now = datetime.now(timezone.utc).isoformat()
    add_chat_message(str(uuid4()), conversation_id, user["sub"], "user", content, None, now)
    history = [{"role": item["role"], "content": item["content"]} for item in list_chat_messages(conversation_id, user["sub"], 20)]
    try:
        answer, provider = await chat_reply(history)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail="The configured AI provider rejected the chat request.") from exc
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        raise HTTPException(status_code=502, detail="The AI provider could not complete this reply. Your message has been saved; you can retry.") from exc
    assistant_message = add_chat_message(str(uuid4()), conversation_id, user["sub"], "assistant", answer, provider, datetime.now(timezone.utc).isoformat())
    if conversation["title"] == "New conversation":
        update_chat_title(conversation_id, user["sub"], content[:70])
    return {"message": assistant_message, "provider": provider}


@app.delete("/api/chat/conversations/{conversation_id}", tags=["chat-studio"])
async def remove_chat_conversation(conversation_id: str, user: dict = Depends(require_user)):
    if not delete_chat_conversation(conversation_id, user["sub"]):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True, "conversation_id": conversation_id}


@app.get("/api/projects", tags=["projects"])
async def get_projects(user: dict = Depends(require_user)):
    return {"projects": list_projects(user["sub"])}

class AssetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    asset_type: str = Field(pattern="^(image|video|audio|document|other)$")
    source_url: HttpUrl
    project_id: str | None = Field(default=None, max_length=80)
    folder_id: str | None = Field(default=None, max_length=80)
    provider: str = Field(default="external", min_length=1, max_length=40)
    prompt: str = Field(default="", max_length=4000)
    metadata: dict = Field(default_factory=dict)


@app.get("/api/assets", tags=["assets"])
async def get_assets(project_id: str | None = None, user: dict = Depends(require_user)):
    return {"assets": list_assets(project_id, user["sub"])}


@app.get("/api/asset-folders", tags=["assets"])
async def get_asset_folders(user: dict = Depends(require_user)):
    return {"folders": list_asset_folders(user["sub"])}


class AssetFolderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class AssetFolderUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@app.post("/api/asset-folders", status_code=201, tags=["assets"])
async def post_asset_folder(payload: AssetFolderCreate, user: dict = Depends(require_user)):
    try:
        folder = create_asset_folder(str(uuid4()), user["sub"], payload.name, datetime.now(timezone.utc).isoformat())
    except Exception as exc:
        if "UNIQUE constraint" in str(exc) or "already exists" in str(exc):
            raise HTTPException(status_code=409, detail="A folder with that name already exists.") from exc
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"folder": folder}


@app.patch("/api/asset-folders/{folder_id}", tags=["assets"])
async def patch_asset_folder(folder_id: str, payload: AssetFolderUpdate, user: dict = Depends(require_user)):
    try:
        folder = update_asset_folder(folder_id, user["sub"], payload.name)
    except Exception as exc:
        if "UNIQUE constraint" in str(exc):
            raise HTTPException(status_code=409, detail="A folder with that name already exists.") from exc
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if folder is None:
        raise HTTPException(status_code=404, detail="Folder not found.")
    return {"folder": folder}


@app.delete("/api/asset-folders/{folder_id}", tags=["assets"])
async def remove_asset_folder(folder_id: str, user: dict = Depends(require_user)):
    if not delete_asset_folder(folder_id, user["sub"]):
        raise HTTPException(status_code=404, detail="Folder not found.")
    return {"deleted": True, "folder_id": folder_id, "assets_preserved": True}


@app.get("/api/assets/stats", tags=["assets"])
async def get_asset_stats(user: dict = Depends(require_user)):
    return asset_library_stats(user["sub"])


class BulkAssetUpdate(BaseModel):
    asset_ids: list[str] = Field(min_length=1, max_length=100)
    project_id: str | None = Field(default=None, max_length=80)
    folder_id: str | None = Field(default=None, max_length=80)
    is_favorite: bool | None = None
    tags: list[str] | None = Field(default=None, max_length=30)


@app.patch("/api/assets/bulk-update", tags=["assets"])
async def patch_assets_bulk(payload: BulkAssetUpdate, user: dict = Depends(require_user)):
    updates = payload.model_dump(exclude_unset=True, exclude={"asset_ids"})
    if not updates:
        raise HTTPException(status_code=422, detail="Choose at least one bulk update.")
    try:
        updated = update_assets_bulk(payload.asset_ids, updates, user["sub"])
    except ValueError as exc:
        message = str(exc)
        status = 404 if "not found" in message.lower() else 422
        raise HTTPException(status_code=status, detail=message) from exc
    return {"assets": updated, "updated_count": len(updated)}


class AssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    project_id: str | None = Field(default=None, max_length=80)
    folder_id: str | None = Field(default=None, max_length=80)
    tags: list[str] | None = Field(default=None, max_length=30)
    is_favorite: bool | None = None


@app.patch('/api/assets/{asset_id}', tags=['assets'])
async def patch_asset(asset_id: str, payload: AssetUpdate, user: dict = Depends(require_user)):
    updates = payload.model_dump(exclude_unset=True)
    try:
        asset = update_asset(asset_id, updates, user["sub"])
    except ValueError as exc:
        raise HTTPException(status_code=404, detail='Project or folder not found.') from exc
    if asset is None:
        raise HTTPException(status_code=404, detail='Asset not found.')
    return {'asset': asset}


@app.delete("/api/assets/{asset_id}", tags=["assets"])
async def remove_asset(asset_id: str, user: dict = Depends(require_user)):
    asset = get_asset(asset_id, user["sub"])
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found.")

    key = validated_private_storage_key(asset)
    if key:
        try:
            await asyncio.to_thread(delete_object, key)
        except MediaStorageNotConfigured as exc:
            raise HTTPException(status_code=503, detail="Private media storage is not configured; asset was not deleted.") from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Could not remove the stored file; asset record was preserved.") from exc

    deleted = delete_asset(asset_id, user["sub"])
    if deleted is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    return {"deleted": True, "asset_id": asset_id, "stored_file_deleted": bool(key)}


@app.get("/api/storage/status", tags=["assets"])
async def get_storage_status(user: dict = Depends(require_user)):
    return storage_status()


@app.get("/api/assets/{asset_id}/preview", tags=["assets"])
async def preview_asset(asset_id: str, user: dict = Depends(require_user)):
    asset = get_asset(asset_id, user["sub"])
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    key = validated_private_storage_key(asset)
    if key:
        try:
            url = await asyncio.to_thread(create_download_url, key, 300)
            return {"url": url, "expires_in": 300}
        except MediaStorageNotConfigured as exc:
            raise HTTPException(status_code=503, detail="Media storage is not configured.") from exc
    source_url = asset.get("source_url", "")
    if source_url.startswith("https://"):
        return {"url": source_url, "expires_in": None}
    raise HTTPException(status_code=404, detail="No preview is available for this asset.")


def validated_private_storage_key(asset: dict) -> str | None:
    metadata = asset.get("metadata") or {}
    key = metadata.get("storage_key")
    if not key:
        return None
    parts = str(key).split("/")
    filename = parts[-1] if parts else ""
    asset_type = asset.get("asset_type")
    allowed_paths = {
        "image": {"images": {"png", "jpg", "webp"}},
        "video": {"videos": {"mp4"}, "renders": {"mp4"}},
        "audio": {"audio": {"mp3", "wav", "ogg", "aac", "flac"}},
        "document": {"renders": {"srt", "json"}},
    }
    expected_project = str(asset.get("project_id") or "unassigned")
    allowed_extensions = allowed_paths.get(asset_type, {}).get(parts[2], set()) if len(parts) == 4 else set()
    valid = (
        len(parts) == 4
        and parts[0] == "projects"
        and parts[1] == expected_project
        and bool(allowed_extensions)
        and filename.startswith(str(asset.get("id", "")) + ".")
        and filename.rsplit(".", 1)[-1] in allowed_extensions
        and asset.get("source_url") == f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}"
    )
    if not valid:
        raise HTTPException(status_code=409, detail="Stored file key failed safety validation.")
    return str(key)


@app.get("/api/assets/{asset_id}/download", tags=["assets"])
async def download_asset(asset_id: str, user: dict = Depends(require_user)):
    asset = get_asset(asset_id, user["sub"])
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    key = validated_private_storage_key(asset)
    if key:
        try:
            url = await asyncio.to_thread(create_download_url, key)
            return RedirectResponse(url, status_code=307)
        except MediaStorageNotConfigured as exc:
            raise HTTPException(status_code=503, detail="Media storage is not configured.") from exc
    source_url = asset.get("source_url", "")
    # External asset downloads must use TLS; never redirect authenticated users to cleartext HTTP.
    if source_url.startswith("https://"):
        return RedirectResponse(source_url, status_code=307)
    raise HTTPException(status_code=404, detail="This asset has no downloadable source.")


@app.post("/api/assets", status_code=201, tags=["assets"])
async def post_asset(payload: AssetCreate, user: dict = Depends(require_user)):
    asset = {
        "id": str(uuid4()),
        "project_id": payload.project_id,
        "folder_id": payload.folder_id,
        "name": payload.name.strip(),
        "asset_type": payload.asset_type,
        "source_url": str(payload.source_url),
        "provider": payload.provider.strip(),
        "prompt": payload.prompt.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "metadata": payload.metadata,
        "owner_id": user["sub"],
    }
    try:
        return {"asset": create_asset(asset)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc




@app.post("/api/projects", status_code=201, tags=["projects"])
async def post_project(payload: ProjectCreate, user: dict = Depends(require_user)):
    brief = payload.brief.strip()
    if len(brief) < 3:
        raise HTTPException(status_code=422, detail="Please enter a longer project brief.")
    name = (payload.name or brief.splitlines()[0]).strip()[:80] or "Untitled project"
    created_at = datetime.now(timezone.utc).isoformat()
    return {"project": create_project(str(uuid4()), name, brief, created_at, user["sub"])}


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    brief: str | None = Field(default=None, min_length=3, max_length=2000)


@app.patch("/api/projects/{project_id}", tags=["projects"])
async def patch_project(project_id: str, payload: ProjectUpdate, user: dict = Depends(require_user)):
    try:
        project = update_project(project_id, payload.model_dump(exclude_unset=True), user["sub"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"project": project}


@app.delete("/api/projects/{project_id}", tags=["projects"])
async def remove_project(project_id: str, user: dict = Depends(require_user)):
    if not delete_project(project_id, user["sub"]):
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"deleted": True, "project_id": project_id, "assets_preserved": True}


class ProjectReferenceRequest(BaseModel):
    reference_kind: str = Field(pattern="^(character|world)$")
    profile: dict


@app.get("/api/projects/{project_id}", tags=["projects"])
async def get_project_detail(project_id: str, user: dict = Depends(require_user)):
    project = get_project(project_id, user["sub"])
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"project": project}


@app.put("/api/projects/{project_id}/references", tags=["projects"])
async def put_project_reference(project_id: str, payload: ProjectReferenceRequest, user: dict = Depends(require_user)):
    project = save_project_reference(project_id, payload.reference_kind, payload.profile, user["sub"])
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"project": project}


class ImageRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=2000)
    size: str = Field(default="1024x1024", pattern="^(1024x1024|1024x1536|1536x1024)$")
    style: str = Field(default="cinematic", pattern="^(cinematic|editorial|illustration|photorealistic|3d|minimal)$")
    project_id: str | None = Field(default=None, max_length=80)
    character_reference: dict | None = None
    world_reference: dict | None = None


@app.get("/api/image/status", tags=["image-studio"])
async def get_image_status(user: dict = Depends(require_user)):
    configured = all(os.getenv(name, "").strip() for name in ("IMAGE_API_BASE_URL", "IMAGE_API_KEY", "IMAGE_MODEL"))
    return {"configured": configured, "provider": "OpenAI-compatible" if configured else None, "model": os.getenv("IMAGE_MODEL", "").strip() if configured else None}


@app.post("/api/image/generate", tags=["image-studio"])
async def image_generate(payload: ImageRequest, user: dict = Depends(require_user)):
    try:
        if payload.project_id and get_project(payload.project_id, user["sub"]) is None:
            raise HTTPException(status_code=404, detail="Project not found.")
        from .character_studio import format_reference_context
        reference_context = format_reference_context(payload.character_reference, payload.world_reference)
        style_guidance = {
            "cinematic": "Cinematic lighting, intentional composition, rich atmosphere, professional visual storytelling.",
            "editorial": "Editorial art direction, refined composition, typography-safe negative space, polished magazine aesthetic.",
            "illustration": "Original detailed illustration, expressive shapes, cohesive palette, deliberate visual hierarchy.",
            "photorealistic": "Photorealistic materials, natural lighting, realistic depth and fine detail.",
            "3d": "High-quality 3D render, physically based materials, controlled studio lighting, refined geometry.",
            "minimal": "Minimalist composition, restrained palette, clean geometry, generous negative space.",
        }
        prompt = payload.prompt.strip() + f"\n\nArt direction: {style_guidance[payload.style]}"
        if reference_context:
            prompt += f"\n\nContinuity references:\n{reference_context}"
        image_url, provider = await generate_image(prompt, payload.size)
        if image_url.startswith("data:image/") and storage_status()["configured"]:
            try:
                header, encoded = image_url.split(",", 1)
                content_type = header.split(";", 1)[0].replace("data:", "", 1)
                image_bytes = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise HTTPException(status_code=502, detail="The image provider returned invalid image data.") from exc
            if len(image_bytes) > 20 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Generated image exceeds the 20 MB storage limit.")
            asset_id = str(uuid4())
            extension = "jpg" if content_type == "image/jpeg" else "webp" if content_type == "image/webp" else "png"
            key = f"projects/{payload.project_id or 'unassigned'}/images/{asset_id}.{extension}"
            await asyncio.to_thread(upload_bytes, key, image_bytes, content_type)
            asset = create_asset({
                "id": asset_id, "project_id": payload.project_id,
                "name": payload.prompt.strip()[:80] or "Generated image",
                "asset_type": "image", "source_url": f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}",
                "provider": provider, "prompt": payload.prompt.strip(),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "metadata": {"storage_key": key, "content_type": content_type, "size_bytes": len(image_bytes), "durable": True, "style": payload.style, "size": payload.size},
                "owner_id": user["sub"],
            })
            download_url = await asyncio.to_thread(create_download_url, key)
            return {"image_url": download_url, "provider": provider, "asset_id": asset["id"], "asset": asset, "stored": True}
        if image_url.startswith("https://"):
            asset = create_asset({
                "id": str(uuid4()), "project_id": payload.project_id,
                "name": payload.prompt.strip()[:80] or "Generated image",
                "asset_type": "image", "source_url": image_url,
                "provider": provider, "prompt": payload.prompt.strip(),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "metadata": {"durable": False, "style": payload.style, "size": payload.size, "provider_url": True},
                "owner_id": user["sub"],
            })
            return {"image_url": image_url, "provider": provider, "asset_id": asset["id"], "asset": asset, "stored": False}
        return {"image_url": image_url, "provider": provider, "stored": False}
    except ImageProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Image generation is not configured yet. Add IMAGE_API_BASE_URL, IMAGE_API_KEY, and IMAGE_MODEL to the API server environment.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The image provider could not complete the request. Check provider configuration and try again.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The image provider returned an unsupported response.") from exc

class StoryGenerationRequest(BaseModel):
    concept: str = Field(min_length=5, max_length=4000)
    genre: str = Field(default="Adventure", min_length=2, max_length=80)
    tone: str = Field(default="Hopeful", min_length=2, max_length=80)
    audience: str = Field(default="General", min_length=2, max_length=80)
    format: str = Field(default="Short film", min_length=2, max_length=80)
    target_length: str = Field(default="5–10 minutes", min_length=2, max_length=80)


@app.post("/api/story/generate", tags=["story-studio"])
async def story_generate(payload: StoryGenerationRequest, user: dict = Depends(require_user)):
    try:
        story, provider = await generate_story(
            payload.concept.strip(),
            payload.genre.strip(),
            payload.tone.strip(),
            payload.audience.strip(),
            payload.format.strip(),
            payload.target_length.strip(),
        )
        return {"story": story, "provider": provider, "mode": story.get("mode", "provider")}
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail="The configured AI provider rejected the story request.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The AI provider could not complete the story request.") from exc
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise HTTPException(status_code=502, detail="The AI provider returned an invalid story package.") from exc


class StoryDocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    project_id: str | None = Field(default=None, max_length=80)
    story: dict


@app.post("/api/story-documents", status_code=201, tags=["story-studio"])
async def save_story_document(payload: StoryDocumentCreate, user: dict = Depends(require_user)):
    if len(json.dumps(payload.story, ensure_ascii=False)) > 50000:
        raise HTTPException(status_code=413, detail="Story document is too large to save.")
    now = datetime.now(timezone.utc).isoformat()
    document = {
        "id": str(uuid4()),
        "project_id": payload.project_id,
        "owner_id": user["sub"],
        "title": payload.title.strip(),
        "story": payload.story,
        "created_at": now,
        "updated_at": now,
    }
    try:
        return {"document": create_story_document(document)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.get("/api/story-documents", tags=["story-studio"])
async def get_story_documents(project_id: str | None = None, user: dict = Depends(require_user)):
    return {"documents": list_story_documents(user["sub"], project_id)}


@app.get("/api/story-documents/{document_id}", tags=["story-studio"])
async def get_story_document_detail(document_id: str, user: dict = Depends(require_user)):
    document = get_story_document(document_id, user["sub"])
    if document is None:
        raise HTTPException(status_code=404, detail="Story document not found.")
    return {"document": document}


class StoryboardRequest(BaseModel):
    brief: str = Field(min_length=5, max_length=4000)
    scene_count: int = Field(default=6, ge=3, le=12)
    project_id: str | None = Field(default=None, max_length=80)
    character_reference: dict | None = None
    world_reference: dict | None = None


class StoryboardSceneImageRequest(BaseModel):
    scene_number: int = Field(ge=1, le=12)
    title: str = Field(min_length=1, max_length=160)
    visual: str = Field(min_length=5, max_length=1800)
    project_id: str | None = Field(default=None, max_length=80)
    style: str = Field(default="cinematic", pattern="^(cinematic|editorial|illustration|photorealistic|3d|minimal)$")
    size: str = Field(default="1024x1024", pattern="^(1024x1024|1024x1536|1536x1024)$")
    character_reference: dict | None = None
    world_reference: dict | None = None


@app.post("/api/storyboard/generate", tags=["storyboard-studio"])
async def storyboard_generate(payload: StoryboardRequest, user: dict = Depends(require_user)):
    try:
        project = get_project(payload.project_id, user["sub"]) if payload.project_id else None
        if payload.project_id and project is None:
            raise HTTPException(status_code=404, detail="Project not found.")
        from .character_studio import format_reference_context
        character = payload.character_reference or (project or {}).get("character_reference")
        world = payload.world_reference or (project or {}).get("world_reference")
        reference_context = format_reference_context(character, world)
        planning_brief = payload.brief.strip() + (f"\n\nContinuity references:\n{reference_context}" if reference_context else "")
        plan, provider = await create_plan(planning_brief)
        workflow = plan.get("workflow") or []
        directions = plan.get("creative_directions") or []
        scenes = []
        for index in range(payload.scene_count):
            source = workflow[index % len(workflow)] if workflow else {}
            direction = directions[index % len(directions)] if directions else "Cinematic visual storytelling"
            scenes.append({
                "scene_number": index + 1,
                "title": source.get("step", f"Scene {index + 1}"),
                "visual": f"{direction}. Show this story beat: {source.get('action', payload.brief.strip())}" + (f" Maintain continuity with these references: {reference_context}" if reference_context else ""),
                "narration": source.get("action", payload.brief.strip()),
                "shot": ["Wide establishing shot", "Medium narrative shot", "Close-up detail", "Over-the-shoulder shot"][index % 4],
                "studio": source.get("studio", "Storyboard Studio"),
            })
        return {"title": plan.get("project_title", "Untitled storyboard"), "summary": plan.get("summary", ""), "scenes": scenes, "provider": provider, "project_id": payload.project_id, "continuity": {"character": bool(character), "world": bool(world)}}
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The configured AI provider could not create the storyboard.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The AI provider returned an invalid storyboard plan.") from exc


@app.post("/api/storyboard/scene-image", tags=["storyboard-studio"])
async def storyboard_scene_image(payload: StoryboardSceneImageRequest, user: dict = Depends(require_user)):
    try:
        project = get_project(payload.project_id, user["sub"]) if payload.project_id else None
        if payload.project_id and project is None:
            raise HTTPException(status_code=404, detail="Project not found.")
        from .character_studio import format_reference_context
        character = payload.character_reference or (project or {}).get("character_reference")
        world = payload.world_reference or (project or {}).get("world_reference")
        reference_context = format_reference_context(character, world)
        style_guidance = {
            "cinematic": "cinematic storyboard frame, coherent lens language, purposeful lighting and composition",
            "editorial": "editorial storyboard frame, clear hierarchy and controlled negative space",
            "illustration": "illustrated storyboard frame with expressive shapes and cohesive palette",
            "photorealistic": "photorealistic storyboard frame with natural materials and believable lighting",
            "3d": "stylized 3D storyboard frame with consistent materials and camera perspective",
            "minimal": "minimal storyboard frame with restrained palette and readable silhouettes",
        }
        prompt = f"Create a single storyboard frame for scene {payload.scene_number}: {payload.title}. {payload.visual}. {style_guidance[payload.style]}. This is one frame in a larger sequence; preserve character identity, costume, proportions, environment geography, landmark placement, lighting direction and palette across scenes. No captions, text, labels, panels, contact sheets or watermarks."
        if reference_context:
            prompt += f"\\n\\nApproved continuity references:\\n{reference_context}"
        image_url, provider = await generate_image(prompt, payload.size)
        asset = None
        stored = False
        if image_url.startswith("data:image/") and storage_status()["configured"]:
            try:
                header, encoded = image_url.split(",", 1)
                content_type = header.split(";", 1)[0].replace("data:", "", 1)
                image_bytes = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise HTTPException(status_code=502, detail="The image provider returned invalid image data.") from exc
            if len(image_bytes) > 20 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Generated storyboard frame exceeds the 20 MB storage limit.")
            asset_id = str(uuid4())
            extension = "jpg" if content_type == "image/jpeg" else "webp" if content_type == "image/webp" else "png"
            key = f"projects/{payload.project_id or 'unassigned'}/images/{asset_id}.{extension}"
            await asyncio.to_thread(upload_bytes, key, image_bytes, content_type)
            asset = create_asset({
                "id": asset_id, "project_id": payload.project_id, "name": f"Scene {payload.scene_number} · {payload.title[:55]}",
                "asset_type": "image", "source_url": f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}",
                "provider": provider, "prompt": prompt, "created_at": datetime.now(timezone.utc).isoformat(),
                "metadata": {"storage_key": key, "content_type": content_type, "size_bytes": len(image_bytes), "durable": True, "scene_number": payload.scene_number, "style": payload.style, "size": payload.size, "role": "storyboard-frame"},
                "owner_id": user["sub"],
            })
            image_url = await asyncio.to_thread(create_download_url, key)
            stored = True
        elif image_url.startswith("https://"):
            asset = create_asset({
                "id": str(uuid4()), "project_id": payload.project_id, "name": f"Scene {payload.scene_number} · {payload.title[:55]}",
                "asset_type": "image", "source_url": image_url, "provider": provider, "prompt": prompt,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "metadata": {"durable": False, "scene_number": payload.scene_number, "style": payload.style, "size": payload.size, "role": "storyboard-frame", "provider_url": True},
                "owner_id": user["sub"],
            })
        return {"scene_number": payload.scene_number, "image_url": image_url, "provider": provider, "asset": asset, "stored": stored}
    except ImageProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Image generation is not configured. Add IMAGE_API_BASE_URL, IMAGE_API_KEY and IMAGE_MODEL on the API server.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The image provider could not create this storyboard frame.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The storyboard image provider returned an unsupported response.") from exc


class VideoGenerateRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=1000)
    ratio: str = Field(default="1280:720", pattern="^(1280:720|720:1280)$")


@app.get("/api/video/providers", tags=["video-studio"])
async def video_providers(user: dict = Depends(require_user)):
    return video_provider_status()


@app.post("/api/video/generate", tags=["video-studio"])
async def video_generate(payload: VideoGenerateRequest, user: dict = Depends(require_user)):
    reservation_id = str(uuid4())
    entitlements.reserve_video(user["sub"], reservation_id)
    try:
        result = await create_video_task(payload.prompt, payload.ratio)
        task_id = result.get("id") or result.get("task_id")
        provider = result.get("provider") or selected_video_provider()
        if not task_id:
            raise HTTPException(status_code=502, detail="The video provider did not return a trackable task ID.")
        register_video_provider_task(str(provider), str(task_id), user["sub"])
        return result
    except VideoProviderNotConfigured as exc:
        entitlements.release_video_reservation(user["sub"], reservation_id)
        raise HTTPException(status_code=503, detail="The selected video provider is not configured on the API server.") from exc
    except httpx.HTTPStatusError as exc:
        entitlements.release_video_reservation(user["sub"], reservation_id)
        raise HTTPException(status_code=502, detail=f"The selected video provider rejected the request (HTTP {exc.response.status_code}). Check model access, usage limits, and prompt requirements.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not reach the selected video provider. Check server connectivity and try again.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The selected video provider returned an unsupported task response.") from exc


@app.get("/api/video/tasks/{task_id}", tags=["video-studio"])
async def video_task_status(task_id: str, provider: str | None = None, user: dict = Depends(require_user)):
    selected = (provider or selected_video_provider()).strip().lower()
    if not owns_video_provider_task(selected, task_id, user["sub"]):
        raise HTTPException(status_code=404, detail="Video task not found.")
    try:
        return await get_video_task(task_id, selected)
    except VideoProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail="The selected video provider is not configured.") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"Could not retrieve the video task (HTTP {exc.response.status_code}).") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not reach the selected video provider task service.") from exc


class ProductionRefineRequest(BaseModel):
    instruction: str = Field(min_length=5, max_length=3000)
    apply: bool = False
    revision: dict | None = None


@app.post("/api/projects/{project_id}/refine", tags=["production"])
async def refine_production_board(project_id: str, payload: ProductionRefineRequest,
                                  user: dict = Depends(require_user)):
    owner_id = user["sub"]
    project = get_project(project_id, owner_id)
    board = get_production_board(project_id, owner_id)
    if project is None or board is None:
        raise HTTPException(status_code=404, detail="Project or production board not found.")
    original_items = board.get("items") or []
    if not original_items:
        raise HTTPException(status_code=409, detail="Add scenes to the production board before refining it.")
    prompt = (
        "You are a professional video editor and production planner. Refine the supplied production board "
        "according to the user's instruction. Return JSON only with keys title, notes, items. "
        "Keep exactly the same number and order of scenes. Each item may contain title, description, "
        "duration_seconds, transition, narration, and notes. Do not invent asset IDs or modify ownership. "
        "Keep scene durations between 1 and 600 seconds; transition must be cut, fade, or crossfade. "
        "Preserve scene intent and continuity unless explicitly asked to change them.\n"
        "USER INSTRUCTION: " + payload.instruction.strip() + "\n"
        "CURRENT BOARD: " + json.dumps({"title": board.get("title"), "notes": board.get("notes"),
                                         "items": original_items}, ensure_ascii=False)
    )
    if payload.apply and isinstance(payload.revision, dict):
        proposed = payload.revision
        provider = "approved-preview"
    else:
        try:
            answer, provider = await chat_reply([{"role": "user", "content": prompt}])
            cleaned = answer.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            proposed = json.loads(cleaned)
        except (httpx.HTTPError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=502, detail="The AI provider did not return a valid structured production revision.") from exc
    revised_items = proposed.get("items") if isinstance(proposed, dict) else None
    if not isinstance(revised_items, list) or len(revised_items) != len(original_items):
        raise HTTPException(status_code=502, detail="The proposed revision changed the scene count; no changes were saved.")
    allowed_transitions = {"cut", "fade", "crossfade"}
    safe_items = []
    for original, revision in zip(original_items, revised_items):
        if not isinstance(revision, dict):
            raise HTTPException(status_code=502, detail="The proposed scene revision is malformed.")
        item = dict(original)
        for key in ("title", "description", "narration", "notes"):
            if key in revision:
                item[key] = str(revision[key])[:2000]
        if "duration_seconds" in revision:
            try:
                duration = float(revision["duration_seconds"])
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=502, detail="A revised scene duration is invalid.") from exc
            if not 1 <= duration <= 600:
                raise HTTPException(status_code=502, detail="A revised scene duration is outside the supported range.")
            item["duration_seconds"] = duration
        if "transition" in revision:
            if revision["transition"] not in allowed_transitions:
                raise HTTPException(status_code=502, detail="A revised scene transition is unsupported.")
            item["transition"] = revision["transition"]
        safe_items.append(item)
    title = str(proposed.get("title") or board.get("title") or project["name"])[:120]
    notes = str(proposed.get("notes") or board.get("notes") or "")[:12000]
    result = {"title": title, "status": board.get("status", "planning"),
              "notes": notes, "items": safe_items}
    if payload.apply:
        saved = save_production_board(project_id, owner_id, title, result["status"],
                                      safe_items, notes, datetime.now(timezone.utc).isoformat())
        return {"applied": True, "provider": provider, "board": saved}
    return {"applied": False, "provider": provider, "preview": result,
            "message": "Review this proposed revision. Send apply=true to save it."}


class VideoRenderRequest(BaseModel):
    asset_ids: list[str] = Field(min_length=1, max_length=20)
    audio_asset_id: str | None = Field(default=None, max_length=80)
    music_asset_id: str | None = Field(default=None, max_length=80)
    ratio: str = Field(default="1280:720", pattern="^(1280:720|720:1280)$")


@app.post("/api/projects/{project_id}/render", tags=["video-studio"])
async def render_project_video(project_id: str, payload: VideoRenderRequest, user: dict = Depends(require_user)):
    owner_id = user["sub"]
    if get_project(project_id, owner_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    if not storage_status()["configured"]:
        raise HTTPException(status_code=503, detail="Private media storage must be configured before rendering.")
    if len(set(payload.asset_ids)) != len(payload.asset_ids):
        raise HTTPException(status_code=422, detail="Duplicate video assets are not allowed.")

    selected = []
    for asset_id in payload.asset_ids:
        asset = get_asset(asset_id, owner_id)
        if asset is None or asset.get("project_id") != project_id or asset.get("asset_type") != "video":
            raise HTTPException(status_code=404, detail="One or more project video assets were not found.")
        key = (asset.get("metadata") or {}).get("storage_key")
        expected_prefix = f"projects/{project_id}/videos/"
        expected_source = f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}" if key else ""
        if not isinstance(key, str) or not key.startswith(expected_prefix) or "/" in key[len(expected_prefix):] or not key.endswith(".mp4") or asset.get("source_url") != expected_source or not expected_source.startswith("s3://"):
            raise HTTPException(status_code=409, detail="Every video input must be archived in this project's private storage.")
        selected.append((asset, key))

    audio_key = None
    if payload.audio_asset_id:
        audio_asset = get_asset(payload.audio_asset_id, owner_id)
        if audio_asset is None or audio_asset.get("project_id") != project_id or audio_asset.get("asset_type") != "audio":
            raise HTTPException(status_code=404, detail="Project narration asset was not found.")
        audio_key = (audio_asset.get("metadata") or {}).get("storage_key")
        expected_prefix = f"projects/{project_id}/audio/"
        expected_source = f"s3://{os.getenv('S3_BUCKET', '').strip()}/{audio_key}" if audio_key else ""
        if not isinstance(audio_key, str) or not audio_key.startswith(expected_prefix) or "/" in audio_key[len(expected_prefix):] or not expected_source.startswith("s3://") or audio_asset.get("source_url") != expected_source:
            raise HTTPException(status_code=409, detail="Narration must be archived in this project's private storage.")

    music_key = None
    if payload.music_asset_id:
        music_asset = get_asset(payload.music_asset_id, owner_id)
        if music_asset is None or music_asset.get("project_id") != project_id or music_asset.get("asset_type") != "audio":
            raise HTTPException(status_code=404, detail="Project background-music asset was not found.")
        music_key = (music_asset.get("metadata") or {}).get("storage_key")
        expected_prefix = f"projects/{project_id}/audio/"
        expected_source = f"s3://{os.getenv('S3_BUCKET', '').strip()}/{music_key}" if music_key else ""
        if not isinstance(music_key, str) or not music_key.startswith(expected_prefix) or "/" in music_key[len(expected_prefix):] or not expected_source.startswith("s3://") or music_asset.get("source_url") != expected_source:
            raise HTTPException(status_code=409, detail="Background music must be archived in this project's private storage.")

    try:
        clips = [await asyncio.to_thread(download_bytes, key) for _, key in selected]
        narration = await asyncio.to_thread(download_bytes, audio_key, 200 * 1024 * 1024) if audio_key else None
        music = await asyncio.to_thread(download_bytes, music_key, 200 * 1024 * 1024) if music_key else None
        from .video_render import VideoRenderError, render_video, validate_rendered_mp4
        rendered = await asyncio.to_thread(render_video, clips, payload.ratio, narration, None, music)
        quality_report = await asyncio.to_thread(validate_rendered_mp4, rendered, len(clips))
        asset_id = str(uuid4())
        key = f"projects/{project_id}/renders/{asset_id}.mp4"
        await asyncio.to_thread(upload_bytes, key, rendered, "video/mp4")
        now = datetime.now(timezone.utc).isoformat()
        asset = create_asset({
            "id": asset_id, "project_id": project_id,
            "name": f"Final render · {now[:10]}",
            "asset_type": "video",
            "source_url": f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}",
            "provider": "studio-renderer", "prompt": "",
            "created_at": now,
            "metadata": {"storage_key": key, "content_type": "video/mp4", "size_bytes": len(rendered), "durable": True, "rendered": True, "quality_report": quality_report, "source_asset_ids": payload.asset_ids, "audio_asset_id": payload.audio_asset_id, "music_asset_id": payload.music_asset_id, "ratio": payload.ratio},
            "owner_id": owner_id,
        })
        download_url = await asyncio.to_thread(create_download_url, key)
        return {"status": "completed", "asset": asset, "download_url": download_url, "size_bytes": len(rendered), "format": "mp4", "quality_report": quality_report}
    except MediaStorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Private media storage is not configured correctly.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        from .video_render import VideoRenderError
        if isinstance(exc, VideoRenderError):
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if isinstance(exc, httpx.HTTPError):
            raise HTTPException(status_code=502, detail="Could not retrieve source media for rendering.") from exc
        raise


class VideoArchiveRequest(BaseModel):
    project_id: str | None = Field(default=None, max_length=80)


@app.post("/api/video/tasks/{task_id}/archive", tags=["video-studio"])
async def archive_video_task(task_id: str, payload: VideoArchiveRequest, provider: str | None = None, user: dict = Depends(require_user)):
    selected = (provider or selected_video_provider()).strip().lower()
    if not owns_video_provider_task(selected, task_id, user["sub"]):
        raise HTTPException(status_code=404, detail="Video task not found.")
    try:
        task = await get_video_task(task_id, selected)
        if task.get("status") != "SUCCEEDED" or not task.get("output_url"):
            raise HTTPException(status_code=409, detail="Only completed videos can be archived.")
        if not storage_status()["configured"]:
            raise HTTPException(status_code=503, detail="Private media storage is not configured.")
        if payload.project_id and get_project(payload.project_id, user["sub"]) is None:
            raise HTTPException(status_code=404, detail="Project not found.")
        from .video_archive import download_runway_output
        video_bytes = await download_runway_output(task["output_url"])
        asset_id = str(uuid4())
        key = f"projects/{payload.project_id or 'unassigned'}/videos/{asset_id}.mp4"
        await asyncio.to_thread(upload_bytes, key, video_bytes, "video/mp4")
        asset = create_asset({
            "id": asset_id, "project_id": payload.project_id,
            "name": f"{task.get('provider', 'video').title()} video {task_id[:12]}", "asset_type": "video",
            "source_url": f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}",
            "provider": task.get("provider", "runway"), "prompt": "",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "metadata": {"storage_key": key, "content_type": "video/mp4", "size_bytes": len(video_bytes), "durable": True, "task_id": task_id},
            "owner_id": user["sub"],
        })
        download_url = await asyncio.to_thread(create_download_url, key)
        return {"asset": asset, "download_url": download_url, "stored": True}
    except VideoProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail="The selected video provider is not configured.") from exc
    except MediaStorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Private media storage is not configured.") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"Could not retrieve the video (HTTP {exc.response.status_code}).") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not download the completed video.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc



# Free / PRO entitlement controls. Paid activation is admin-only and requires
# an explicit verified-payment reference; no checkout or auto-billing is enabled.
class UpgradeRequest(BaseModel):
    plan: str = Field(pattern="^(jupiter|saturn|neptune)$")


class PlanLimitUpdate(BaseModel):
    plan: str = Field(pattern="^(free|trial|jupiter|saturn|neptune)$")
    video_limit: int | None = Field(default=None, ge=0, le=100000)
    period_days: int = Field(default=30, ge=1, le=366)
    trial_days: int = Field(default=0, ge=0, le=30)
    enabled: bool = True


class PaidPlanActivation(BaseModel):
    owner_id: str = Field(min_length=1, max_length=200)
    plan: str = Field(pattern="^(jupiter|saturn|neptune)$")
    payment_reference: str = Field(min_length=4, max_length=200)


def require_entitlement_admin(authorization: str | None = Header(default=None, alias="Authorization")):
    configured = os.getenv("STUDIO_ADMIN_SECRET", "").strip()
    supplied = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not configured or not supplied or not hmac.compare_digest(configured, supplied):
        raise HTTPException(status_code=401, detail="Administrator authorization required.")


@app.get("/api/admin/operations/health", tags=["admin", "operations"])
async def get_admin_operations_health(_: None = Depends(require_entitlement_admin)):
    """Return a secret-free operational snapshot for the authorized operator."""
    database = {"status": "unknown"}
    queue = {"queued": 0, "running": 0, "failed": 0}
    workers = {"active": 0, "stale": 0}
    try:
        with connect() as db:
            db.execute("SELECT 1").fetchone()
            database = {"status": "healthy", "backend": "postgres" if getattr(db, "is_postgres", False) else "sqlite"}
            for row in db.execute("SELECT status, COUNT(*) AS total FROM auto_studio_jobs GROUP BY status").fetchall():
                if row["status"] in queue:
                    queue[row["status"]] = int(row["total"])
            heartbeat_rows = db.execute("SELECT last_seen_at FROM worker_heartbeats").fetchall()
            now = datetime.now(timezone.utc)
            for row in heartbeat_rows:
                try:
                    seen = datetime.fromisoformat(row["last_seen_at"])
                    if seen.tzinfo is None:
                        seen = seen.replace(tzinfo=timezone.utc)
                    if (now - seen).total_seconds() <= 180:
                        workers["active"] += 1
                    else:
                        workers["stale"] += 1
                except (TypeError, ValueError):
                    workers["stale"] += 1
    except Exception as exc:
        database = {"status": "unavailable", "error": type(exc).__name__}

    storage_config = storage_status()
    checks = {
        "database": database["status"] == "healthy",
        "authentication_configured": bool(os.getenv("SUPABASE_URL", "").strip()),
        "private_storage_configured": bool(storage_config.get("configured")),
        "payments_offline": os.getenv("STUDIO_PAYMENTS_ENABLED", "false").strip().lower() != "true",
    }
    overall = "healthy" if checks["database"] and checks["authentication_configured"] else "degraded"
    return {
        "status": overall,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "database": database,
        "queue": queue,
        "workers": workers,
        "integrations": {
            "private_storage_provider": storage_config.get("provider", "s3-compatible"),
            "youtube_oauth_configured": bool(os.getenv("YOUTUBE_CLIENT_ID", "").strip() and os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()),
            "payments_enabled": os.getenv("STUDIO_PAYMENTS_ENABLED", "false").strip().lower() == "true",
        },
        "notes": [
            "Storage reports configuration only; no object is read or modified.",
            "Worker liveness uses a 180-second heartbeat window.",
            "No credentials, tokens, database URLs, or storage endpoints are returned.",
        ],
    }


@app.get("/api/entitlements", tags=["entitlements"])
async def get_entitlement_status(user: dict = Depends(require_user)):
    return entitlements.status(user["sub"])


@app.post("/api/entitlements/trial/accept", tags=["entitlements"])
async def accept_pro_trial(user: dict = Depends(require_user)):
    return entitlements.accept_trial(user["sub"])


@app.post("/api/entitlements/upgrade-request", tags=["entitlements"])
async def create_upgrade_request(payload: UpgradeRequest, user: dict = Depends(require_user)):
    return entitlements.request_upgrade(user["sub"], payload.plan)


@app.get("/api/entitlements/notifications", tags=["entitlements"])
async def get_entitlement_notifications(user: dict = Depends(require_user)):
    return {"notifications": entitlements.notifications(user["sub"])}


@app.post("/api/entitlements/notifications/{notification_id}/read", tags=["entitlements"])
async def read_entitlement_notification(notification_id: str, user: dict = Depends(require_user)):
    if not entitlements.mark_notification_read(user["sub"], notification_id):
        raise HTTPException(status_code=404, detail="Notification not found.")
    return {"read": True}


@app.put("/api/admin/entitlements/plan-limits", tags=["admin-entitlements"])
async def update_entitlement_plan_limits(payload: PlanLimitUpdate,
        _: None = Depends(require_entitlement_admin)):
    return entitlements.configure_plan(payload.plan, payload.video_limit,
        payload.period_days, payload.trial_days, payload.enabled)


@app.post("/api/admin/entitlements/activate-paid", tags=["admin-entitlements"])
async def admin_activate_paid_plan(payload: PaidPlanActivation,
        _: None = Depends(require_entitlement_admin)):
    # Defense in depth: manual activation is unavailable while the cash system is offline.
    if os.getenv("STUDIO_PAYMENTS_ENABLED", "false").strip().lower() != "true":
        raise HTTPException(status_code=503, detail="Paid activation is offline. No payment can be accepted or used to unlock PRO.")
    # Privileged operation: an administrator attests that payment was verified externally.
    return entitlements.activate_paid_plan(payload.owner_id, payload.plan, payload.payment_reference)


class AutoCreateRequest(BaseModel):
    prompt: str = Field(min_length=10, max_length=4000)
    style: str = Field(default="cinematic", pattern="^(cinematic|documentary|anime|illustration|photorealistic|3d|minimal|editorial)$")
    output_format: str = Field(default="youtube-video", pattern="^(youtube-video|youtube-short|social-reel|story-video|image-set)$")


@app.post("/api/auto/jobs", status_code=202, tags=["auto-studio"])
async def start_auto_job(payload: AutoCreateRequest, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"), user: dict = Depends(require_user)):
    """Start an owner-scoped asynchronous end-to-end video production job."""
    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()
        if not 8 <= len(idempotency_key) <= 128 or any(not (char.isalnum() or char in "-_.:") for char in idempotency_key):
            raise HTTPException(status_code=400, detail="Idempotency-Key must be 8-128 letters, digits, or - _ . : characters.")
    if os.getenv("AUTO_STUDIO_GENERATION_ENABLED", "").strip().lower() != "true":
        raise HTTPException(status_code=503, detail="Automatic generation is disabled until the account owner explicitly enables provider usage on the API server.")
    if payload.output_format == "image-set":
        raise HTTPException(status_code=422, detail="Image-set auto production is not supported by the video runner yet.")
    if not storage_status()["configured"]:
        raise HTTPException(status_code=503, detail="Private media storage must be configured before Auto Studio can archive generated scenes.")
    if not video_provider_status()["runway"]["configured"]:
        raise HTTPException(status_code=503, detail="Runway API is not configured.")
    if not os.getenv("RUNWAY_OUTPUT_HOSTS", "").strip():
        raise HTTPException(status_code=503, detail="Configure the exact trusted Runway output hosts before starting Auto Studio.")
    channel_feedback = None
    production_prompt = payload.prompt.strip()
    try:
        if youtube.status(user["sub"]).get("connected"):
            channel_feedback = await youtube_brain.build_feedback_context(user["sub"])
            channel_prompt = youtube_brain.prompt_context(channel_feedback)
            if channel_prompt:
                production_prompt += "\\n\\n" + channel_prompt
    except (youtube.YouTubeNotConfigured, LookupError, httpx.HTTPError):
        channel_feedback = {"available": False}
    job_id = str(uuid4())
    reservation = entitlements.reserve_video(user["sub"], job_id, idempotency_key)
    job_id = reservation["job_id"]
    now = datetime.now(timezone.utc).isoformat()
    details = {
        "entitlement_plan": entitlements.status(user["sub"])["plan"],
        "entitlement_reservation": True,
        "channel_feedback_used": bool(channel_feedback and channel_feedback.get("ready")),
        "channel_feedback_video_count": channel_feedback.get("tracked_video_count", 0) if channel_feedback else 0,
        "channel_feedback_sample_count": channel_feedback.get("performance_sample_count", 0) if channel_feedback else 0,
        "channel_feedback_note": "Retention and watch-time patterns are descriptive guidance, not predictions."
            if channel_feedback and channel_feedback.get("ready")
            else "No usable channel performance history was available; the supplied prompt and style will guide production."
    }
    job = create_auto_job({"id":job_id,"owner_id":user["sub"],"prompt":production_prompt,"style":payload.style,"output_format":payload.output_format,"status":"queued","stage":"queued","progress":0,"message":"Production is queued.","created_at":now,"updated_at":now,"details":details,"idempotency_key":idempotency_key})
    return {"job":job,"channel_feedback":details,"message":"Auto Studio production started."}

@app.get("/api/auto/jobs", tags=["auto-studio"])
async def get_auto_jobs(user: dict = Depends(require_user)):
    return {"jobs":list_auto_jobs(user["sub"],20)}

@app.get("/api/operations/overview", tags=["operations"])
async def get_operations_overview(user: dict = Depends(require_user)):
    """Return only this owner's queue metrics plus aggregate worker liveness."""
    return get_owner_operations_summary(user["sub"])

@app.get("/api/operations/incidents", tags=["operations"])
async def get_operations_incidents(user: dict = Depends(require_user)):
    return {"incidents": list_owner_auto_incidents(user["sub"], 50)}

@app.get("/api/operations/analytics", tags=["operations"])
async def get_operations_analytics(user: dict = Depends(require_user)):
    return get_owner_auto_analytics(user["sub"], 100)


class IncidentReview(BaseModel):
    note: str = Field(default="", max_length=1000)


@app.post("/api/operations/incidents/{incident_id}/review", tags=["operations"])
async def mark_operations_incident_reviewed(incident_id: str, payload: IncidentReview,
                                            user: dict = Depends(require_user)):
    incident = review_auto_incident(incident_id, user["sub"], payload.note)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return {"incident": incident, "message": "Incident marked as reviewed."}



@app.post("/api/auto/jobs/{job_id}/cancel", tags=["auto-studio"])
async def cancel_auto_job(job_id: str, user: dict = Depends(require_user)):
    job = request_auto_job_cancel(job_id, user["sub"])
    if job is None:
        raise HTTPException(status_code=404, detail="Auto Studio job not found.")
    return {"job": job, "message": "Cancellation requested."}

@app.post("/api/auto/jobs/{job_id}/reconcile", tags=["auto-studio"])
async def reconcile_auto_job_provider_tasks(job_id: str, user: dict = Depends(require_user)):
    """Recover successful provider outputs already submitted; never starts new generation."""
    job = get_auto_job(job_id, user["sub"])
    if job is None:
        raise HTTPException(status_code=404, detail="Auto Studio job not found.")
    scene_retries = (job.get("details") or {}).get("scene_retries") or {}
    has_pending_scene_retry = any(
        isinstance(state, dict) and (
            state.get("status") in {"provider_task_pending", "provider_submission_started"}
            or (state.get("status") == "completed" and state.get("final_video_rebuild_required"))
        )
        for state in scene_retries.values()
    )
    if job.get("status") not in ("interrupted", "failed", "running") and not (
        job.get("status") == "completed" and has_pending_scene_retry
    ):
        raise HTTPException(status_code=409, detail="Only interrupted productions or completed productions with a pending approved scene retry can be reconciled.")
    from .auto_runner import reconcile_archived_provider_tasks
    try:
        result = await reconcile_archived_provider_tasks(job_id, user["sub"])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"job": get_auto_job(job_id, user["sub"]), "reconciliation": result}


@app.get("/api/auto/jobs/{job_id}", tags=["auto-studio"])
async def get_auto_job_status(job_id: str, user: dict = Depends(require_user)):
    job = get_auto_job(job_id, user["sub"])
    if job is None:
        raise HTTPException(status_code=404, detail="Auto Studio job not found.")
    # Persisted presigned URLs expire quickly. Refresh the URL from the
    # owner-scoped asset record whenever a completed job is read.
    details = dict(job.get("details") or {})
    details.pop("download_url", None)
    final_asset_id = details.get("final_asset_id")
    if final_asset_id:
        asset = get_asset(str(final_asset_id), user["sub"])
        if asset is not None:
            try:
                key = validated_private_storage_key(asset)
                if key:
                    details["download_url"] = await asyncio.to_thread(create_download_url, key)
                    details["download_expires_in"] = 300
                    details["download_endpoint"] = f"/api/assets/{asset['id']}/download"
            except (HTTPException, MediaStorageNotConfigured, ValueError):
                # The job remains readable even if storage is temporarily unavailable.
                pass
    job["details"] = details
    return {"job": job}


class AutoSceneRetryApproval(BaseModel):
    scene_number: int = Field(ge=1, le=8)
    approved: bool


@app.post("/api/auto/jobs/{job_id}/scene-retry", status_code=202, tags=["auto-studio"])
async def approve_auto_scene_retry(job_id: str, payload: AutoSceneRetryApproval,
                                   background_tasks: BackgroundTasks,
                                   user: dict = Depends(require_user)):
    """Explicitly approve one visual-review retry; never retries scenes automatically."""
    if not payload.approved:
        raise HTTPException(status_code=422, detail="Explicit approval is required before a scene retry can be submitted.")
    if os.getenv("AUTO_STUDIO_GENERATION_ENABLED", "").strip().lower() != "true":
        raise HTTPException(status_code=503, detail="Scene regeneration is disabled until the account owner enables provider usage.")
    if not storage_status()["configured"] or not video_provider_status()["runway"]["configured"]:
        raise HTTPException(status_code=503, detail="Runway and private media storage must both be configured.")
    job = get_auto_job(job_id, user["sub"])
    if job is None:
        raise HTTPException(status_code=404, detail="Auto Studio job not found.")
    if job.get("status") != "completed":
        raise HTTPException(status_code=409, detail="A scene retry is available only after the original production is complete.")
    details = job.get("details") or {}
    review = details.get("visual_review") or {}
    if review.get("status") != "completed":
        raise HTTPException(status_code=409, detail="This production has no completed visual review to approve.")
    retry_plan = review.get("targeted_retry_plan") or []
    target = next((row for row in retry_plan if row.get("scene_number") == payload.scene_number), None)
    if not target:
        raise HTTPException(status_code=404, detail="That scene is not flagged in this visual review.")
    retries = details.get("scene_retries") or {}
    previous = retries.get(str(payload.scene_number)) or {}
    if previous and not (previous.get("status") == "failed" and previous.get("safe_to_retry") is True):
        raise HTTPException(status_code=409, detail="A previous retry attempt exists. Reconcile or review its provider state before approving another generation.")
    reservation_id = str(uuid4())
    entitlements.reserve_video(user["sub"], reservation_id)
    retries[str(payload.scene_number)] = {"status": "queued", "approved_at": datetime.now(timezone.utc).isoformat(),
        "entitlement_reservation_id": reservation_id}
    details["scene_retries"] = retries
    update_auto_job(job_id, user["sub"], {"details": details, "updated_at": datetime.now(timezone.utc).isoformat(),
        "message": f"Approved retry for scene {payload.scene_number} is queued.", "stage": "scene_retry_queued"})
    from .auto_runner import run_approved_scene_retry
    background_tasks.add_task(run_approved_scene_retry, job_id, user["sub"], payload.scene_number)
    return {"accepted": True, "scene_number": payload.scene_number,
            "message": "Only the approved scene has been submitted for regeneration."}


@app.post("/api/auto/create", tags=["auto-studio"])
async def auto_create(payload: AutoCreateRequest, user: dict = Depends(require_user)):
    """Turn one prompt into an owned project and a production-ready board.

    This creates the production blueprint only; it never mislabels a plan as rendered media.
    """
    brief = (
        f"Create a {payload.output_format} in a {payload.style} visual style. "
        f"Creator brief: {payload.prompt.strip()}"
    )
    channel_feedback = None
    try:
        if youtube.status(user["sub"]).get("connected"):
            channel_feedback = await youtube_brain.build_feedback_context(user["sub"])
            channel_prompt = youtube_brain.prompt_context(channel_feedback)
            if channel_prompt:
                brief += "\\n\\n" + channel_prompt
    except (youtube.YouTubeNotConfigured, LookupError, httpx.HTTPError):
        channel_feedback = {"available": False, "message": "Channel feedback could not be loaded; the production brief was used without it."}
    try:
        plan, provider = await create_plan(brief)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="The AI planner could not create this production plan.") from exc

    now = datetime.now(timezone.utc).isoformat()
    project_id = str(uuid4())
    title = str(plan.get("project_title") or "Untitled production")[:120].strip() or "Untitled production"
    project = create_project(project_id, title, brief, now, user["sub"])
    workflow = plan.get("workflow") if isinstance(plan.get("workflow"), list) else []
    items = []
    for index, step in enumerate(workflow[:40], start=1):
        if not isinstance(step, dict):
            continue
        step_title = str(step.get("step") or f"Scene {index}")[:120]
        action = str(step.get("action") or "")[:2000]
        studio = str(step.get("studio") or "AI Director")[:80]
        items.append({
            "id": str(uuid4()),
            "scene_number": index,
            "title": step_title,
            "description": f"{studio}: {action}".strip(),
            "duration_seconds": 10,
            "transition": "cut",
            "status": "planned",
            "asset_ids": [],
            "narration": "",
        })
    board = save_production_board(
        project_id, user["sub"], f"{title} — Auto Production",
        "planning", items,
        f"Style: {payload.style}\nOutput: {payload.output_format}\n\n{plan.get('summary', '')}",
        now,
    )
    return {
        "project": project,
        "board": board,
        "creative_plan": plan,
        "planner": provider,
        "channel_feedback": {
            "used": bool(channel_feedback and channel_feedback.get("ready")),
            "tracked_video_count": channel_feedback.get("tracked_video_count", 0) if channel_feedback else 0,
            "performance_sample_count": channel_feedback.get("performance_sample_count", 0) if channel_feedback else 0,
            "note": "Channel performance is used as descriptive guidance, not a prediction." if channel_feedback and channel_feedback.get("ready") else "No usable channel feedback was available; your prompt and selected style were used."
        },
        "status": "blueprint_ready",
        "media_generated": False,
        "message": "Your production blueprint is ready. Media generation and final rendering are separate steps and have not run yet.",
    }


class ProductionTimelineItem(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    scene_number: int = Field(ge=1, le=100)
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    duration_seconds: int = Field(default=10, ge=1, le=3600)
    transition: str = Field(default="cut", pattern="^(cut|fade|dissolve|wipe|match-cut|other)$")
    status: str = Field(default="planned", pattern="^(planned|in-progress|review|complete)$")
    asset_ids: list[str] = Field(default_factory=list, max_length=20)
    narration: str = Field(default="", max_length=3000)


class ProductionBoardUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    status: str = Field(default="planning", pattern="^(planning|in-production|review|complete|on-hold)$")
    items: list[ProductionTimelineItem] = Field(default_factory=list, max_length=100)
    notes: str = Field(default="", max_length=8000)


@app.get("/api/projects/{project_id}/production", tags=["production-pipeline"])
async def get_project_production(project_id: str, user: dict = Depends(require_user)):
    if get_project(project_id, user["sub"]) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    board = get_production_board(project_id, user["sub"])
    return {"board": board}


@app.put("/api/projects/{project_id}/production", tags=["production-pipeline"])
async def put_project_production(project_id: str, payload: ProductionBoardUpdate, user: dict = Depends(require_user)):
    items = [item.model_dump() for item in payload.items]
    seen = set()
    for item in items:
        if item["id"] in seen:
            raise HTTPException(status_code=422, detail="Timeline item IDs must be unique.")
        seen.add(item["id"])
    try:
        board = save_production_board(
            project_id, user["sub"], payload.title.strip(), payload.status,
            items, payload.notes.strip(), datetime.now(timezone.utc).isoformat(),
        )
    except ValueError as exc:
        message = str(exc)
        raise HTTPException(status_code=404 if message == "Project not found." else 422, detail=message) from exc
    return {"board": board}



class ClipCreateRequest(BaseModel):
    source_asset_id: str = Field(min_length=1, max_length=80)
    start_seconds: float = Field(ge=0, le=86400)
    duration_seconds: float = Field(ge=1, le=180)


@app.post("/api/clips", status_code=201, tags=["clipping-studio"])
async def create_video_clip(payload: ClipCreateRequest, user: dict = Depends(require_user)):
    """Create a real MP4 excerpt from an owned, privately archived source video."""
    source_asset = get_asset(payload.source_asset_id, user["sub"])
    if source_asset is None:
        raise HTTPException(status_code=404, detail="Source video not found.")
    if source_asset.get("asset_type") != "video":
        raise HTTPException(status_code=422, detail="Choose a video asset as the clip source.")
    if not storage_status()["configured"]:
        raise HTTPException(status_code=503, detail="Private media storage must be configured to create and save clips.")
    source_key = validated_private_storage_key(source_asset)
    if not source_key:
        raise HTTPException(status_code=422, detail="Archive this video to private My Assets storage before clipping it.")
    if payload.start_seconds + payload.duration_seconds > 86400:
        raise HTTPException(status_code=422, detail="Clip end time is outside the supported source duration.")

    clip_id = str(uuid4())
    project_id = source_asset.get("project_id")
    key = f"projects/{project_id or 'unassigned'}/videos/{clip_id}.mp4"
    uploaded = False
    try:
        source_bytes = await asyncio.to_thread(download_bytes, source_key, 500 * 1024 * 1024)
        with tempfile.TemporaryDirectory(prefix="studio-clip-") as temp_dir:
            source_path = Path(temp_dir) / "source.mp4"
            output_path = Path(temp_dir) / "clip.mp4"
            source_path.write_bytes(source_bytes)
            video_info = await asyncio.to_thread(probe_video, source_path)
            if payload.start_seconds + payload.duration_seconds > video_info["duration_seconds"] + 0.05:
                raise HTTPException(status_code=422, detail="Clip end time exceeds the source video's duration.")
            await asyncio.to_thread(render_clip, source_path, output_path, payload.start_seconds, payload.duration_seconds)
            if output_path.stat().st_size > 500 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Rendered clip exceeds the 500 MB storage limit.")
            clip_bytes = output_path.read_bytes()
        await asyncio.to_thread(upload_bytes, key, clip_bytes, "video/mp4")
        uploaded = True
        now = datetime.now(timezone.utc).isoformat()
        asset = create_asset({
            "id": clip_id, "project_id": project_id,
            "name": f"{source_asset.get('name', 'Video')[:70]} · Clip",
            "asset_type": "video",
            "source_url": f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}",
            "provider": "ffmpeg", "prompt": "",
            "created_at": now,
            "metadata": {
                "storage_key": key, "content_type": "video/mp4",
                "size_bytes": len(clip_bytes), "durable": True,
                "source_asset_id": source_asset["id"],
                "clip_start_seconds": payload.start_seconds,
                "clip_duration_seconds": payload.duration_seconds,
                "processing": "ffmpeg-h264-aac",
            },
            "owner_id": user["sub"],
        })
        return {"asset": asset, "clip": {"start_seconds": payload.start_seconds,
                "duration_seconds": payload.duration_seconds, "size_bytes": len(clip_bytes)},
                "message": "MP4 clip rendered and saved to My Assets."}
    except ClipProcessingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MediaStorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Private media storage is not configured.") from exc
    except HTTPException:
        raise
    except Exception as exc:
        if uploaded:
            try:
                await asyncio.to_thread(delete_object, key)
            except Exception:
                pass
        raise HTTPException(status_code=502, detail="The clip could not be saved. The source asset was preserved.") from exc


class AnimationPlanRequest(BaseModel):
    brief: str = Field(min_length=5, max_length=4000)
    scenes: list[dict] = Field(default_factory=list, max_length=24)


@app.post("/api/animation/plan", tags=["animation-studio"])
async def animation_plan(payload: AnimationPlanRequest):
    return create_animation_plan(payload.brief.strip(), payload.scenes)


class AudioPlanRequest(BaseModel):
    brief: str = Field(min_length=5, max_length=4000)
    scenes: list[dict] = Field(default_factory=list, max_length=24)


class AudioSynthesisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    voice: str = Field(default="alloy", pattern="^(alloy|ash|coral|echo|fable|onyx|nova|sage|shimmer)$")
    response_format: str = Field(default="mp3", pattern="^(mp3|wav|opus|aac|flac)$")
    project_id: str | None = Field(default=None, max_length=80)


class SubtitleRequest(BaseModel):
    scenes: list[dict] = Field(min_length=1, max_length=100)


@app.get("/api/audio/status", tags=["audio-studio"])
async def get_audio_status(user: dict = Depends(require_user)):
    return audio_provider_status()


@app.post("/api/audio/synthesize", tags=["audio-studio"])
async def audio_synthesize(payload: AudioSynthesisRequest, user: dict = Depends(require_user)):
    if payload.project_id and get_project(payload.project_id, user["sub"]) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        audio_bytes, audio_format = await synthesize_speech(payload.text, payload.voice, payload.response_format)
        stored = False
        if storage_status()["configured"]:
            asset_id = str(uuid4())
            content_types = {"mp3": "audio/mpeg", "wav": "audio/wav", "opus": "audio/ogg", "aac": "audio/aac", "flac": "audio/flac"}
            extension = "ogg" if audio_format == "opus" else audio_format
            content_type = content_types[audio_format]
            key = f"projects/{payload.project_id or 'unassigned'}/audio/{asset_id}.{extension}"
            await asyncio.to_thread(upload_bytes, key, audio_bytes, content_type)
            asset = create_asset({
                "id": asset_id, "project_id": payload.project_id,
                "name": f"Narration · {payload.text[:56]}",
                "asset_type": "audio", "source_url": f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}",
                "provider": "openai-compatible-tts", "prompt": payload.text,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "metadata": {"storage_key": key, "content_type": content_type, "size_bytes": len(audio_bytes), "durable": True, "voice": payload.voice, "format": audio_format},
                "owner_id": user["sub"],
            })
            stored = True
        else:
            asset_id = ""
            content_type = {"mp3": "audio/mpeg", "wav": "audio/wav", "opus": "audio/ogg", "aac": "audio/aac", "flac": "audio/flac"}[audio_format]
        headers = {"X-Audio-Provider": "openai-compatible-tts", "X-Audio-Stored": "true" if stored else "false"}
        if stored:
            headers["X-Asset-Id"] = asset_id
        return StreamingResponse(iter([audio_bytes]), media_type=content_type, headers=headers)
    except AudioProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Text-to-speech is not configured. Add AUDIO_API_BASE_URL, AUDIO_API_KEY and AUDIO_TTS_MODEL on the API server.") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"The audio provider rejected the synthesis request (HTTP {exc.response.status_code}).") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not reach the configured audio provider.") from exc
    except MediaStorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Private media storage is not configured correctly.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The audio provider returned an unsupported response.") from exc


@app.post("/api/audio/subtitles", tags=["audio-studio"])
async def audio_subtitles(payload: SubtitleRequest, user: dict = Depends(require_user)):
    return {"srt": create_srt(payload.scenes), "timing_mode": "estimated-from-text", "note": "Subtitle timing is an editable estimate. Use forced alignment against the final narration audio for word-level accuracy."}


@app.post("/api/audio/plan", tags=["audio-studio"])
async def audio_plan(payload: AudioPlanRequest):
    return create_audio_plan(payload.brief.strip(), payload.scenes)


class StudioProfileRequest(BaseModel):
    brief: str = Field(min_length=5, max_length=2000)
    style: str = Field(default="Cinematic", min_length=2, max_length=40)


@app.post("/api/character/profile", tags=["character-studio"])
async def character_profile(payload: StudioProfileRequest):
    return {"profile": create_character_profile(payload.brief.strip(), payload.style), "provider": "profile-builder"}


@app.post("/api/world/profile", tags=["world-studio"])
async def world_profile(payload: StudioProfileRequest):
    return {"profile": create_world_profile(payload.brief.strip(), payload.style), "provider": "profile-builder"}


class PlanRequest(BaseModel):
    brief: str = Field(min_length=3, max_length=4000)


@app.post("/api/director/plan", tags=["ai-director"])
async def director_plan(payload: PlanRequest, user: dict = Depends(require_user)):
    try:
        brain = youtube_brain.build_context(user["sub"])
        context = youtube_brain.prompt_context(brain)
        plan, provider = await create_plan(payload.brief.strip(), context)
        return {"plan": plan, "provider": provider, "channel_brain_used": bool(context and provider != "starter-planner")}
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The configured AI provider could not complete the plan. Check provider settings and try again.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="The AI provider returned an invalid plan. Please try again.") from exc


# YouTube channel intelligence — read-only OAuth scopes.
@app.get("/api/youtube/status", tags=["youtube"])
async def youtube_status(user: dict = Depends(require_user)):
    return youtube.status(user["sub"])


@app.get("/api/youtube/connect", tags=["youtube"])
async def youtube_connect(user: dict = Depends(require_user)):
    try:
        return {"authorization_url": youtube.authorization_url(user["sub"]), "access": "read-only"}
    except youtube.YouTubeNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/youtube/oauth/callback", tags=["youtube"])
async def youtube_oauth_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    from urllib.parse import quote
    frontend = os.getenv("YOUTUBE_APP_RETURN_URL", "http://localhost:3000")
    if error or not code or not state:
        return RedirectResponse(frontend + "?youtube=authorization_failed")
    try:
        await youtube.oauth_callback(code, state)
        return RedirectResponse(frontend + "?youtube=connected")
    except (youtube.YouTubeNotConfigured, ValueError, httpx.HTTPError):
        # Provider exception text can contain request details; keep callback URLs and browser messages generic.
        return RedirectResponse(frontend + "?youtube=connection_error&reason=oauth_failed")


@app.delete("/api/youtube/connection", tags=["youtube"])
async def youtube_disconnect(user: dict = Depends(require_user)):
    youtube.disconnect(user["sub"])
    return {"disconnected": True}


@app.get("/api/youtube/tracking", tags=["youtube"])
async def youtube_video_tracking(user: dict = Depends(require_user)):
    return {"videos": youtube.tracking(user["sub"])}


@app.get("/api/youtube/brain", tags=["youtube"])
async def get_youtube_brain(user: dict = Depends(require_user)):
    return youtube_brain.build_context(user["sub"])


@app.get("/api/youtube/insights", tags=["youtube"])
async def youtube_performance_insights(days: int = 30, user: dict = Depends(require_user)):
    if days < 7 or days > 90:
        raise HTTPException(status_code=422, detail="days must be between 7 and 90.")
    return youtube_insights.insights(user["sub"], days)


@app.get("/api/youtube/overview", tags=["youtube"])
async def youtube_overview(user: dict = Depends(require_user)):
    try:
        return await youtube.overview(user["sub"])
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except youtube.YouTubeNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="YouTube could not return channel data. Reconnect if authorization has changed.") from exc


class YouTubeMonitoringUpdate(BaseModel):
    enabled: bool


@app.get("/api/youtube/monitoring", tags=["youtube"])
async def get_youtube_monitoring(user: dict = Depends(require_user)):
    return youtube_monitoring.settings(user["sub"])


@app.put("/api/youtube/monitoring", tags=["youtube"])
async def update_youtube_monitoring(payload: YouTubeMonitoringUpdate, user: dict = Depends(require_user)):
    try:
        return youtube_monitoring.set_enabled(user["sub"], payload.enabled)
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/internal/youtube-monitor/run", tags=["internal"])
async def run_youtube_monitor(authorization: str | None = Header(default=None, alias="Authorization")):
    # Called only by a deployment scheduler. The secret is never exposed to browsers.
    secret = authorization.removeprefix("Bearer ").strip() if authorization else None
    try:
        return await youtube_monitoring.run_daily(secret)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail="Scheduled monitor authorization failed.") from exc


class YouTubeTrendRequest(BaseModel):
    query: str = Field(min_length=2, max_length=100)
    region: str = Field(default="US", pattern="^[A-Z]{2}$")


@app.post("/api/youtube/trends", tags=["youtube"])
async def youtube_trend_research(payload: YouTubeTrendRequest, user: dict = Depends(require_user)):
    try:
        return await youtube.trends(payload.query.strip(), payload.region)
    except youtube.YouTubeNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="YouTube trend search is temporarily unavailable.") from exc


class YouTubeTitleRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    audience: str = Field(default="general audience", max_length=120)


@app.post("/api/youtube/title-ideas", tags=["youtube"])
async def youtube_title_ideas(payload: YouTubeTitleRequest, user: dict = Depends(require_user)):
    connection = youtube.status(user["sub"])
    if not connection["connected"]:
        raise HTTPException(status_code=409, detail="Connect a YouTube channel first to use its style context.")
    try:
        overview = await youtube.overview(user["sub"])
        recent = overview.get("videos", [])[:12]
        brain = youtube_brain.build_context(user["sub"])
        profile_context = youtube_brain.prompt_context(brain)
        prompt = (
            "Act as a responsible YouTube channel strategist. Suggest 10 original, accurate, non-misleading titles. "
            "Use the channel's own title patterns as style guidance, but do not copy titles. Avoid fake urgency, "
            "unsupported claims, keyword stuffing, or guaranteed performance claims. Return numbered titles and "
            "one short rationale each.\nTOPIC: " + payload.topic +
            "\nAUDIENCE: " + payload.audience +
            "\nCHANNEL: " + overview["channel"]["title"] +
            "\nRECENT CHANNEL TITLES: " + json.dumps([v["title"] for v in recent], ensure_ascii=False) +
            profile_context
        )
        answer, provider = await chat_reply([{"role":"user","content":prompt}])
        return {"ideas":answer,"provider":provider,"channel":overview["channel"]["title"],"based_on_recent_videos":len(recent),"channel_brain_used":bool(profile_context and provider != "starter-chat")}
    except youtube.YouTubeNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not load channel context or generate title ideas.") from exc


@app.get("/api/youtube/content-performance", tags=["youtube"])
async def youtube_content_performance(days: int = 28, limit: int = 20, user: dict = Depends(require_user)):
    if days < 7 or days > 90:
        raise HTTPException(status_code=422, detail="days must be between 7 and 90.")
    if limit < 1 or limit > 50:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 50.")
    try:
        return await youtube_content.content_performance(user["sub"], days, limit)
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except youtube.YouTubeNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="YouTube per-video analytics are unavailable. Confirm the channel's Analytics permissions and try again.") from exc


class YouTubePublishPackageRequest(BaseModel):
    video_asset_id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=30)
    privacy_status: str = Field(default="private", pattern="^(private|unlisted|public)$")
    thumbnail_asset_id: str | None = Field(default=None, max_length=80)


@app.post("/api/youtube/publish-package", tags=["youtube"])
async def youtube_publish_package(payload: YouTubePublishPackageRequest,
                                  user: dict = Depends(require_user)):
    owner_id = user["sub"]
    video = get_asset(payload.video_asset_id, owner_id)
    if video is None or video.get("asset_type") != "video":
        raise HTTPException(status_code=404, detail="Owned final video asset not found.")
    metadata = video.get("metadata") or {}
    project_id = video.get("project_id")
    key = metadata.get("storage_key")
    expected_prefix = f"projects/{project_id}/renders/" if project_id else ""
    expected_source = f"s3://{os.getenv('S3_BUCKET', '').strip()}/{key}" if key else ""
    if (not project_id or not isinstance(key, str) or not key.startswith(expected_prefix)
            or "/" in key[len(expected_prefix):] or not key.endswith(".mp4")
            or video.get("source_url") != expected_source or not expected_source.startswith("s3://")):
        raise HTTPException(status_code=409, detail="Only a privately archived final MP4 can be packaged for YouTube.")
    thumbnail = None
    if payload.thumbnail_asset_id:
        thumbnail = get_asset(payload.thumbnail_asset_id, owner_id)
        if thumbnail is None or thumbnail.get("asset_type") != "image" or thumbnail.get("project_id") != project_id:
            raise HTTPException(status_code=404, detail="Owned project thumbnail image not found.")
    clean_tags = []
    for tag in payload.tags:
        value = " ".join(str(tag).split())[:30]
        if value and value not in clean_tags:
            clean_tags.append(value)
    if not storage_status().get("configured"):
        raise HTTPException(status_code=503, detail="Private media storage is not configured for upload-package downloads.")
    connection = youtube.status(owner_id)
    download_url = create_download_url(key)
    return {
        "package": {
            "title": payload.title.strip(), "description": payload.description.strip(),
            "tags": clean_tags, "privacy_status": payload.privacy_status,
            "video_asset_id": video["id"], "project_id": project_id,
            "video_download_url": download_url,
            "thumbnail_asset_id": thumbnail["id"] if thumbnail else None,
        },
        "channel_connected": bool(connection.get("connected")),
        "upload_enabled": False,
        "blocked_reason": "The current YouTube OAuth connection is read-only. Channel-owner approval and a separately authorized upload scope are required before any upload can be enabled.",
        "published": False,
        "message": "Publish package prepared only. No video, thumbnail, or channel metadata was uploaded or changed."
    }


class YouTubeStrategyRequest(BaseModel):
    topic: str = Field(default="", max_length=100)
    region: str = Field(default="IN", pattern="^[A-Z]{2}$")


@app.post("/api/youtube/strategy", tags=["youtube"])
async def youtube_channel_strategy(payload: YouTubeStrategyRequest, user: dict = Depends(require_user)):
    owner_id = user["sub"]
    context = await youtube_brain.build_feedback_context(owner_id)
    if not context or not context.get("connected", context.get("ready", False)):
        raise HTTPException(status_code=409, detail="Connect your YouTube channel and refresh its analytics before building a channel strategy.")
    trend_research = None
    if payload.topic.strip():
        try:
            trend_research = await youtube.trends(payload.topic.strip(), payload.region)
        except youtube.YouTubeNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail="Public YouTube trend research is temporarily unavailable.") from exc
    evidence = (trend_research or {}).get("videos", [])[:10]
    prompt = (
        "Build a practical, evidence-led YouTube channel strategy for the channel owner. "
        "Use the supplied private channel history and retention signals only as internal guidance; "
        "never reveal private analytics, exact private metrics, or private video-performance details in public-facing title, hook, script, or brief copy. "
        "Separate observed evidence from hypotheses and unknowns. Compare like formats and acknowledge small samples. "
        "Do not infer causation, promise performance, or copy another creator's title, script, thumbnail, or distinctive expression. "
        "Return these sections: CHANNEL PATTERNS, WHAT THE DATA CANNOT TELL US, CONTENT OPPORTUNITIES, "
        "5 ORIGINAL VIDEO CONCEPTS (each with premise, hook, title option, and visual direction), "
        "and AUTO STUDIO PRODUCTION BRIEF. Make the final production brief ready to paste into Auto Studio.\n"
        "PRIVATE CHANNEL CONTEXT (internal guidance only): " + youtube_brain.prompt_context(context) + "\n"
        "OPTIONAL TOPIC: " + (payload.topic.strip() or "Choose opportunities from the channel's demonstrated subject area.") + "\n"
        "PUBLIC TREND SAMPLE (limited discovery sample): " + json.dumps(evidence, ensure_ascii=False)
    )
    try:
        answer, provider = await chat_reply([{"role": "user", "content": prompt}])
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The AI provider could not build the channel strategy.") from exc
    return {
        "strategy": answer,
        "provider": provider,
        "channel_feedback_used": bool(context.get("ready")),
        "tracked_video_count": context.get("tracked_video_count", 0),
        "retention_sample_count": context.get("performance_sample_count", 0),
        "trend_sample_count": len(evidence),
        "trend_query": payload.topic.strip() or None,
        "privacy": "Private channel metrics are used only as internal planning guidance and are not included in public-facing copy."
    }


class YouTubeTrendBriefRequest(BaseModel):
    query: str = Field(min_length=2, max_length=100)
    region: str = Field(default="IN", pattern="^[A-Z]{2}$")


@app.post("/api/youtube/trend-brief", tags=["youtube"])
async def youtube_trend_brief(payload: YouTubeTrendBriefRequest, user: dict = Depends(require_user)):
    try:
        research = await youtube.trends(payload.query.strip(), payload.region)
        evidence = research.get("videos", [])[:12]
        prompt = (
            "Create a concise YouTube opportunity brief from this public search sample. "
            "Identify recurring subject angles and explain what is evidenced versus uncertain. "
            "Then propose 5 original video concepts with distinct hooks and one-sentence premises. "
            "Do not copy titles, scripts, thumbnails, or creators' distinctive expression. "
            "Do not claim guaranteed performance or treat views-per-day as causal proof. "
            "Mention sample limitations. Return clear headings.\n"
            "SEARCH QUERY: " + payload.query.strip() + "\n"
            "PUBLIC SAMPLE: " + json.dumps(evidence, ensure_ascii=False)
        )
        answer, provider = await chat_reply([{"role": "user", "content": prompt}])
        return {"research": research, "brief": answer, "provider": provider,
                "concept_count": 5, "originality": "concepts are newly written; source titles are evidence only"}
    except youtube.YouTubeNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="YouTube trend research is temporarily unavailable.") from exc

