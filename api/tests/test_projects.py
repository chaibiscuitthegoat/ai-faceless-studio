import pytest\nfrom fastapi.testclient import TestClient

from app import storage
from app import main as main_module
from app.main import app


def test_project_creation_and_listing(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test-studio.db")
    with TestClient(app) as client:
        created = client.post(
            "/api/projects",
            json={"brief": "A short documentary about deep sea exploration"},
        )
        assert created.status_code == 201
        project = created.json()["project"]
        assert project["name"] == "A short documentary about deep sea exploration"
        assert project["status"] == "draft"

        listed = client.get("/api/projects")
        assert listed.status_code == 200
        assert len(listed.json()["projects"]) == 1
        assert listed.json()["projects"][0]["id"] == project["id"]


def test_project_brief_validation():
    with TestClient(app) as client:
        response = client.post("/api/projects", json={"brief": "x"})
        assert response.status_code == 422


def test_ai_director_returns_starter_plan_without_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "director-test.db")
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/director/plan",
            json={"brief": "Create a Roblox adventure game about exploring a floating island"},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "starter-planner"
    assert payload["plan"]["project_title"].startswith("Create a Roblox")
    assert any("Game Development Studio" == step["studio"] for step in payload["plan"]["workflow"])


def test_image_generation_reports_missing_provider_configuration(monkeypatch):
    monkeypatch.delenv("IMAGE_API_BASE_URL", raising=False)
    monkeypatch.delenv("IMAGE_API_KEY", raising=False)
    monkeypatch.delenv("IMAGE_MODEL", raising=False)
    with TestClient(app) as client:
        response = client.post(
            "/api/image/generate",
            json={"prompt": "A bright paper-cut illustration of a treehouse"},
        )
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"].lower()


def test_storyboard_generates_requested_number_of_scenes(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "storyboard-test.db")
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    with TestClient(app) as client:
        response = client.post("/api/storyboard/generate", json={"brief": "A documentary about mysterious deep sea creatures", "scene_count": 5})
    assert response.status_code == 200
    data = response.json()
    assert len(data["scenes"]) == 5
    assert data["scenes"][0]["scene_number"] == 1
    assert data["scenes"][0]["shot"]
    assert data["provider"] == "starter-planner"


def test_project_references_persist_and_load(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "references-test.db")
    with TestClient(app) as client:
        created = client.post("/api/projects", json={"brief": "A fantasy animation about a sky city"})
        project_id = created.json()["project"]["id"]
        character = {"name": "Mira", "brief": "A curious explorer", "continuity_rules": ["Keep the compass"]}
        saved = client.put(f"/api/projects/{project_id}/references", json={"reference_kind": "character", "profile": character})
        assert saved.status_code == 200
        assert saved.json()["project"]["character_reference"] == character
        loaded = client.get(f"/api/projects/{project_id}")
        assert loaded.status_code == 200
        assert loaded.json()["project"]["character_reference"] == character
        assert loaded.json()["project"]["world_reference"] is None


def test_project_reference_returns_404_for_unknown_project(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "missing-reference.db")
    with TestClient(app) as client:
        response = client.put("/api/projects/missing/references", json={"reference_kind": "world", "profile": {"name": "Sky City"}})
    assert response.status_code == 404


def test_asset_library_saves_and_filters_project_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "assets-test.db")
    with TestClient(app) as client:
        project_response = client.post(
            "/api/projects",
            json={"brief": "A short animated science explainer"},
        )
        project_id = project_response.json()["project"]["id"]
        saved = client.post(
            "/api/assets",
            json={
                "name": "Opening frame",
                "asset_type": "image",
                "source_url": "https://cdn.example.test/opening.png",
                "project_id": project_id,
                "provider": "image-provider",
                "prompt": "A bright illustrated laboratory",
                "metadata": {"width": 1024, "height": 1024},
            },
        )
        assert saved.status_code == 201
        asset = saved.json()["asset"]
        assert asset["project_id"] == project_id
        assert asset["metadata"] == {"width": 1024, "height": 1024}

        listed = client.get("/api/assets", params={"project_id": project_id})
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["assets"]] == [asset["id"]]
        assert client.get("/api/assets").json()["assets"][0]["name"] == "Opening frame"


def test_asset_library_rejects_unknown_project(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "assets-missing-project.db")
    with TestClient(app) as client:
        response = client.post(
            "/api/assets",
            json={
                "name": "Unlinked clip",
                "asset_type": "video",
                "source_url": "https://cdn.example.test/clip.mp4",
                "project_id": "missing-project",
            },
        )
    assert response.status_code == 404


def test_asset_library_requires_http_url():
    with TestClient(app) as client:
        response = client.post(
            "/api/assets",
            json={"name": "Invalid", "asset_type": "image", "source_url": "javascript:alert(1)"},
        )
    assert response.status_code == 422


def test_generated_image_is_archived_to_private_object_storage(tmp_path, monkeypatch):
    import base64
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "stored-image.db")
    monkeypatch.setattr(main_module, "storage_status", lambda: {"configured": True})
    uploaded = {}
    monkeypatch.setattr(main_module, "upload_bytes", lambda key, body, content_type: uploaded.update(key=key, body=body, content_type=content_type))
    monkeypatch.setattr(main_module, "create_download_url", lambda key: "https://storage.example.test/signed-image")
    image_data = base64.b64encode(b"fake-png-bytes").decode("ascii")
    async def fake_generate_image(prompt, size):
        assert "Art direction: Cinematic lighting" in prompt
        assert size == "1024x1024"
        return f"data:image/png;base64,{image_data}", "test-image-model"
    monkeypatch.setattr(main_module, "generate_image", fake_generate_image)

    with TestClient(app) as client:
        project = client.post("/api/projects", json={"brief": "A space exploration short film"}).json()["project"]
        response = client.post(
            "/api/image/generate",
            json={"prompt": "A colorful illustrated moon base", "project_id": project["id"], "style": "cinematic"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["stored"] is True
        assert payload["image_url"] == "https://storage.example.test/signed-image"
        assert payload["asset"]["project_id"] == project["id"]
        assert uploaded["body"] == b"fake-png-bytes"
        assert uploaded["content_type"] == "image/png"
        listing = client.get("/api/assets", params={"project_id": project["id"]}).json()["assets"]
        assert len(listing) == 1
        assert listing[0]["metadata"]["durable"] is True
        download = client.get(f"/api/assets/{payload['asset_id']}/download", follow_redirects=False)
        assert download.status_code == 307
        assert download.headers["location"] == "https://storage.example.test/signed-image"


def test_s3_adapter_uploads_private_object_and_signs_download(monkeypatch):
    from app import media_storage

    calls = {}
    class FakeS3Client:
        def put_object(self, **kwargs):
            calls["put"] = kwargs
        def generate_presigned_url(self, operation, Params, ExpiresIn):
            calls["signed"] = {"operation": operation, "params": Params, "expires": ExpiresIn}
            return "https://private.example.test/signed"

    monkeypatch.setenv("S3_BUCKET", "studio-private")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "test-access")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "test-secret")
    monkeypatch.setenv("S3_REGION", "auto")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://objects.example.test")
    monkeypatch.setattr(media_storage, "_client", lambda: FakeS3Client())

    assert media_storage.storage_status()["configured"] is True
    assert media_storage.upload_bytes("projects/p1/image.png", b"png-data", "image/png") == "projects/p1/image.png"
    url = media_storage.create_download_url("projects/p1/image.png")

    assert calls["put"]["Bucket"] == "studio-private"
    assert calls["put"]["Key"] == "projects/p1/image.png"
    assert calls["put"]["ContentType"] == "image/png"
    assert calls["put"]["ServerSideEncryption"] == "AES256"
    assert calls["signed"]["operation"] == "get_object"
    assert calls["signed"]["expires"] == 300
    assert url == "https://private.example.test/signed"


def test_s3_adapter_requires_bucket_and_credentials(monkeypatch):
    from app.media_storage import MediaStorageNotConfigured, create_download_url, upload_bytes

    monkeypatch.delenv("S3_BUCKET", raising=False)
    monkeypatch.delenv("S3_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("S3_SECRET_ACCESS_KEY", raising=False)

    try:
        upload_bytes("x.png", b"x", "image/png")
        assert False, "Expected missing storage configuration to be rejected"
    except MediaStorageNotConfigured:
        pass
    try:
        create_download_url("x.png")
        assert False, "Expected missing storage configuration to be rejected"
    except MediaStorageNotConfigured:
        pass



def test_asset_metadata_can_be_renamed_and_reassigned(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "asset-update.db")
    with TestClient(app) as client:
        first = client.post("/api/projects", json={"brief": "First creative project"}).json()["project"]
        second = client.post("/api/projects", json={"brief": "Second creative project"}).json()["project"]
        created = client.post("/api/assets", json={
            "name": "Draft image", "asset_type": "image",
            "source_url": "https://cdn.example.test/draft.png",
            "project_id": first["id"], "provider": "test"
        })
        asset_id = created.json()["asset"]["id"]

        renamed = client.patch(f"/api/assets/{asset_id}", json={"name": "Final cover"})
        assert renamed.status_code == 200
        assert renamed.json()["asset"]["name"] == "Final cover"
        assert renamed.json()["asset"]["project_id"] == first["id"]

        reassigned = client.patch(f"/api/assets/{asset_id}", json={"project_id": second["id"]})
        assert reassigned.status_code == 200
        assert reassigned.json()["asset"]["project_id"] == second["id"]

        unassigned = client.patch(f"/api/assets/{asset_id}", json={"project_id": None})
        assert unassigned.status_code == 200
        assert unassigned.json()["asset"]["project_id"] is None


def test_asset_update_rejects_missing_asset_or_project(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "asset-update-missing.db")
    with TestClient(app) as client:
        missing_asset = client.patch("/api/assets/missing", json={"name": "Renamed"})
        assert missing_asset.status_code == 404
        created = client.post("/api/assets", json={
            "name": "Draft", "asset_type": "image",
            "source_url": "https://cdn.example.test/draft.png"
        })
        asset_id = created.json()["asset"]["id"]
        missing_project = client.patch(f"/api/assets/{asset_id}", json={"project_id": "missing"})
        assert missing_project.status_code == 404


def test_s3_adapter_deletes_exact_private_object(monkeypatch):
    from app import media_storage

    calls = []
    class FakeS3Client:
        def delete_object(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setenv("S3_BUCKET", "studio-private")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "test-access")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "test-secret")
    monkeypatch.setattr(media_storage, "_client", lambda: FakeS3Client())

    media_storage.delete_object("projects/unassigned/images/asset-123.png")
    assert calls == [{
        "Bucket": "studio-private",
        "Key": "projects/unassigned/images/asset-123.png",
    }]


def test_s3_adapter_rejects_traversal_key(monkeypatch):
    from app import media_storage

    monkeypatch.setenv("S3_BUCKET", "studio-private")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "test-access")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "test-secret")
    try:
        media_storage.delete_object("projects/../other/secret.png")
        assert False, "Expected traversal key to be rejected"
    except ValueError as error:
        assert "Invalid" in str(error)



def test_image_provider_status_does_not_expose_credentials(monkeypatch):
    monkeypatch.setenv("IMAGE_API_BASE_URL", "https://images.example.test/v1")
    monkeypatch.setenv("IMAGE_API_KEY", "private-test-key")
    monkeypatch.setenv("IMAGE_MODEL", "image-model")
    with TestClient(app) as client:
        response = client.get("/api/image/status")
    assert response.status_code == 200
    assert response.json() == {
        "configured": True,
        "provider": "OpenAI-compatible",
        "model": "image-model",
    }
    assert "private-test-key" not in response.text


def test_image_generation_saves_provider_url_as_external_asset(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "external-image.db")
    async def fake_generate_image(prompt, size):
        assert "Art direction: Original detailed illustration" in prompt
        assert size == "1536x1024"
        return "https://cdn.example.test/generated.png", "test-image-model"
    monkeypatch.setattr(main_module, "generate_image", fake_generate_image)
    with TestClient(app) as client:
        response = client.post("/api/image/generate", json={
            "prompt": "An illustrated floating botanical garden",
            "style": "illustration",
            "size": "1536x1024",
        })
        assert response.status_code == 200
        data = response.json()
        assert data["stored"] is False
        assert data["asset"]["source_url"] == "https://cdn.example.test/generated.png"
        assert data["asset"]["metadata"]["durable"] is False
        assets = client.get("/api/assets").json()["assets"]
        assert len(assets) == 1
        assert assets[0]["id"] == data["asset_id"]


def test_image_generation_rejects_invalid_project_before_provider_call(monkeypatch):
    called = {"value": False}
    async def fake_generate_image(prompt, size):
        called["value"] = True
        return "https://cdn.example.test/generated.png", "test-image-model"
    monkeypatch.setattr(main_module, "generate_image", fake_generate_image)
    with TestClient(app) as client:
        response = client.post("/api/image/generate", json={
            "prompt": "A colorful illustrated mountain village",
            "project_id": "not-owned",
        })
    assert response.status_code == 404
    assert called["value"] is False

def test_cross_account_project_asset_and_folder_isolation(tmp_path, monkeypatch):
    from app.auth import require_user

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "account-isolation.db")
    app.dependency_overrides[require_user] = lambda: {"sub": "account-alice"}
    with TestClient(app) as alice:
        project_response = alice.post(
            "/api/projects",
            json={"brief": "Private project owned by Alice"},
        )
        assert project_response.status_code == 201
        project_id = project_response.json()["project"]["id"]

        asset_response = alice.post(
            "/api/assets",
            json={
                "name": "Private asset",
                "asset_type": "image",
                "source_url": "https://cdn.example.test/private.png",
                "project_id": project_id,
            },
        )
        assert asset_response.status_code == 201
        asset_id = asset_response.json()["asset"]["id"]

        folder_response = alice.post(
            "/api/asset-folders",
            json={"name": "Alice private folder"},
        )
        assert folder_response.status_code == 201
        folder_id = folder_response.json()["folder"]["id"]

    app.dependency_overrides[require_user] = lambda: {"sub": "account-bob"}
    with TestClient(app) as bob:
        assert bob.get("/api/projects").json()["projects"] == []
        assert bob.get(f"/api/projects/{project_id}").status_code == 404
        assert bob.patch(f"/api/projects/{project_id}", json={"name": "Stolen"}).status_code == 404
        assert bob.delete(f"/api/projects/{project_id}").status_code == 404
        assert bob.get(f"/api/projects/{project_id}/production").status_code == 404

        assert bob.get("/api/assets").json()["assets"] == []
        assert bob.get("/api/asset-folders").json()["folders"] == []
        assert bob.get(f"/api/assets/{asset_id}/preview").status_code == 404
        assert bob.get(f"/api/assets/{asset_id}/download").status_code == 404
        assert bob.patch(f"/api/assets/{asset_id}", json={"name": "Stolen"}).status_code == 404
        assert bob.delete(f"/api/assets/{asset_id}").status_code == 404
        assert bob.patch(f"/api/asset-folders/{folder_id}", json={"name": "Stolen"}).status_code == 404
        assert bob.delete(f"/api/asset-folders/{folder_id}").status_code == 404
\n

@pytest.mark.asyncio
async def test_video_provider_tasks_are_private_to_creating_account(tmp_path, monkeypatch):
    import pytest
    from app.auth import require_user

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "video-task-owners.db")
    storage.initialize()
    provider_calls = []

    async def fake_create_video_task(prompt, ratio):
        return {"id": "provider-task-alice", "provider": "runway", "status": "queued"}

    async def fake_get_video_task(task_id, provider=None):
        provider_calls.append((task_id, provider))
        return {"id": task_id, "status": "running"}

    monkeypatch.setattr(main_module, "create_video_task", fake_create_video_task)
    monkeypatch.setattr(main_module, "get_video_task", fake_get_video_task)
    monkeypatch.setattr(main_module, "selected_video_provider", lambda: "runway")

    app.dependency_overrides[require_user] = lambda: {"sub": "video-alice"}
    with TestClient(app) as alice:
        created = await alice.post("/api/video/generate", json={"prompt": "An original animated landscape"})
        assert created.status_code == 200
        assert created.json()["id"] == "provider-task-alice"
        status = await alice.get("/api/video/tasks/provider-task-alice")
        assert status.status_code == 200

    app.dependency_overrides[require_user] = lambda: {"sub": "video-bob"}
    with TestClient(app) as bob:
        denied = await bob.get("/api/video/tasks/provider-task-alice")
        assert denied.status_code == 404

    assert provider_calls == [("provider-task-alice", "runway")]
\n