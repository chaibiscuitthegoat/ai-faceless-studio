"""Game planning documents. Uses the existing project and asset library."""

import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .auth import require_user
from .storage import connect, get_asset, get_project

router = APIRouter(prefix="/api/game-documents", tags=["game-studio"])


class PlanningEntry(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    notes: str = Field(default="", max_length=4000)


class GamePlan(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(min_length=1, max_length=120)
    brief: str = Field(min_length=5, max_length=4000)
    genre: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=80)
    visual_direction: str = Field(min_length=1, max_length=2000)
    design_document: str = Field(default="", max_length=12000)
    mechanics: str = Field(default="", max_length=8000)
    progression: str = Field(default="", max_length=8000)
    levels: list[PlanningEntry] = Field(default_factory=list, max_length=40)
    scenes: list[PlanningEntry] = Field(default_factory=list, max_length=40)
    asset_plan: list[PlanningEntry] = Field(default_factory=list, max_length=80)
    asset_ids: list[str] = Field(default_factory=list, max_length=80)
    project_id: str | None = Field(default=None, max_length=80)


def _check_links(plan: GamePlan, owner: str) -> None:
    if plan.project_id and get_project(plan.project_id, owner) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    for asset_id in set(plan.asset_ids):
        if len(asset_id) > 80 or get_asset(asset_id, owner) is None:
            raise HTTPException(status_code=404, detail="Asset not found.")


def _document(row) -> dict:
    plan = json.loads(row["document_json"])
    plan["project_id"] = row["project_id"]
    return {
        "id": row["id"],
        "plan": plan,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


@router.get("")
def list_game_documents(user: dict = Depends(require_user)):
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM game_documents WHERE owner_id = ? ORDER BY updated_at DESC LIMIT 100",
            (user["sub"],),
        ).fetchall()
    return {"documents": [_document(row) for row in rows]}


@router.post("", status_code=201)
def create_game_document(plan: GamePlan, user: dict = Depends(require_user)):
    owner = user["sub"]
    _check_links(plan, owner)
    now = datetime.now(timezone.utc).isoformat()
    document_id = str(uuid4())
    with connect() as db:
        db.execute(
            "INSERT INTO game_documents (id, project_id, owner_id, title, document_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (document_id, plan.project_id or None, owner, plan.title, plan.model_dump_json(), now, now),
        )
    return {"document": {"id": document_id, "plan": plan.model_dump(), "created_at": now, "updated_at": now}}


@router.get("/{document_id}")
def get_game_document(document_id: str, user: dict = Depends(require_user)):
    with connect() as db:
        row = db.execute("SELECT * FROM game_documents WHERE id = ? AND owner_id = ?", (document_id, user["sub"])).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Game document not found.")
    return {"document": _document(row)}


@router.put("/{document_id}")
def update_game_document(document_id: str, plan: GamePlan, user: dict = Depends(require_user)):
    owner = user["sub"]
    _check_links(plan, owner)
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        result = db.execute(
            "UPDATE game_documents SET project_id = ?, title = ?, document_json = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
            (plan.project_id or None, plan.title, plan.model_dump_json(), now, document_id, owner),
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Game document not found.")
        row = db.execute("SELECT * FROM game_documents WHERE id = ? AND owner_id = ?", (document_id, owner)).fetchone()
    return {"document": _document(row)}
