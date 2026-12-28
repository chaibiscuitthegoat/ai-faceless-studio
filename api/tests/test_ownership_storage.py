from app import storage


def test_owner_scoped_projects_and_assets_are_isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "ownership.db")
    storage.initialize()
    alice = "auth-user-alice"
    bob = "auth-user-bob"

    storage.create_project("alice-project", "Alice", "Alice's private project", "2026-01-01", owner_id=alice)
    storage.create_project("bob-project", "Bob", "Bob's private project", "2026-01-02", owner_id=bob)
    storage.create_project("legacy-project", "Legacy", "Unassigned legacy project", "2025-12-01")

    assert [p["id"] for p in storage.list_projects(alice)] == ["alice-project"]
    assert [p["id"] for p in storage.list_projects(bob)] == ["bob-project"]
    assert [p["id"] for p in storage.list_projects()] == ["legacy-project"]
    assert storage.get_project("bob-project", alice) is None
    assert storage.get_project("legacy-project", alice) is None

    alice_asset = {
        "id": "alice-asset", "project_id": "alice-project", "name": "Alice asset",
        "asset_type": "image", "source_url": "https://cdn.example.test/alice.png",
        "created_at": "2026-01-01", "owner_id": alice,
    }
    bob_asset = {
        "id": "bob-asset", "project_id": "bob-project", "name": "Bob asset",
        "asset_type": "image", "source_url": "https://cdn.example.test/bob.png",
        "created_at": "2026-01-02", "owner_id": bob,
    }
    storage.create_asset(alice_asset)
    storage.create_asset(bob_asset)

    assert [a["id"] for a in storage.list_assets(owner_id=alice)] == ["alice-asset"]
    assert [a["id"] for a in storage.list_assets(owner_id=bob)] == ["bob-asset"]
    assert storage.get_asset("bob-asset", alice) is None
    assert storage.update_asset("bob-asset", {"name": "Hijacked"}, owner_id=alice) is None
    assert storage.get_asset("bob-asset", bob)["name"] == "Bob asset"


def test_assets_cannot_link_to_another_users_project(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "ownership-link.db")
    storage.initialize()
    storage.create_project("bob-project", "Bob", "Private", "2026-01-01", owner_id="bob")
    try:
        storage.create_asset({
            "id": "alice-asset", "project_id": "bob-project", "name": "Cross-account",
            "asset_type": "image", "source_url": "https://cdn.example.test/file.png",
            "created_at": "2026-01-01", "owner_id": "alice",
        })
        assert False, "Cross-account project assignment should be rejected"
    except ValueError as error:
        assert str(error) == "Project not found"


def _create_test_auto_job(job_id, owner_id, created_at):
    return storage.create_auto_job({
        "id": job_id, "owner_id": owner_id, "prompt": "A detailed test production prompt",
        "style": "cinematic", "output_format": "youtube-video",
        "status": "queued", "stage": "queued", "progress": 0,
        "message": "Queued", "details": {}, "created_at": created_at, "updated_at": created_at,
    })


def test_auto_job_queue_claim_is_atomic_and_owner_scoped(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "jobs.db")
    storage.initialize()
    _create_test_auto_job("job-a", "alice", "2026-12-28T10:00:00+00:00")
    claimed = storage.claim_next_auto_job("worker-a")
    assert claimed["id"] == "job-a"
    assert claimed["status"] == "running"
    assert claimed["attempt_count"] == 1
    assert claimed["worker_id"] == "worker-a"
    assert storage.claim_next_auto_job("worker-b") is None
    assert storage.get_auto_job("job-a", "bob") is None


def test_auto_job_cancel_is_owner_scoped_and_queued_jobs_cancel_immediately(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "cancel.db")
    storage.initialize()
    _create_test_auto_job("job-a", "alice", "2026-12-28T10:00:00+00:00")
    assert storage.request_auto_job_cancel("job-a", "bob") is None
    cancelled = storage.request_auto_job_cancel("job-a", "alice")
    assert cancelled["status"] == "cancelled"


def test_stale_auto_job_recovery_only_requeues_pre_generation_work(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "recovery.db")
    storage.initialize()
    _create_test_auto_job("job-safe", "alice", "2026-12-28T10:00:00+00:00")
    _create_test_auto_job("job-paid", "alice", "2026-12-28T10:00:01+00:00")
    with storage.connect() as db:
        db.execute("UPDATE auto_studio_jobs SET status='running',stage='planning',lease_expires_at='2000-01-01T00:00:00+00:00' WHERE id='job-safe'")
        db.execute("UPDATE auto_studio_jobs SET status='running',stage='generating_video',lease_expires_at='2000-01-01T00:00:00+00:00' WHERE id='job-paid'")
    report = storage.recover_stale_auto_jobs()
    assert report == {"requeued_before_generation": 1, "interrupted_after_generation_started": 1}
    assert storage.get_auto_job("job-safe", "alice")["status"] == "queued"
    assert storage.get_auto_job("job-paid", "alice")["status"] == "interrupted"


def test_postgres_connection_translates_queries_and_schema_introspection():
    class FakeCursor:
        def __init__(self, rows=None):
            self.rows = rows or []
            self.query = None
            self.params = None
        def fetchall(self):
            return self.rows

    class FakeConnection:
        def __init__(self):
            self.last = None
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def execute(self, query, params=()):
            self.last = (query, params)
            return FakeCursor([{"name": "id"}] if "information_schema.columns" in query else [])

    from app.storage import PostgresConnection
    raw = FakeConnection()
    db = PostgresConnection(raw)
    db.execute("SELECT * FROM projects WHERE id = ? AND owner_id = ?", ("p1", "u1"))
    assert raw.last == ("SELECT * FROM projects WHERE id = %s AND owner_id = %s", ("p1", "u1"))
    row = db.execute("PRAGMA table_info(projects)").fetchall()[0]
    assert row["name"] == "id"
    assert "table_name=%s" in raw.last[0]
    db.execute("BEGIN IMMEDIATE")
    assert raw.last[0] == "BEGIN"
    db.execute("CREATE TABLE demo (id INTEGER PRIMARY KEY AUTOINCREMENT)")
    assert "GENERATED BY DEFAULT AS IDENTITY" in raw.last[0]


def test_postgres_queue_claim_uses_skip_locked(monkeypatch):
    from app.storage import PostgresConnection
    class FakeCursor:
        def fetchone(self):
            return {"id": "job-pg", "owner_id": "owner-pg"}
    class FakeConnection:
        def __init__(self):
            self.queries = []
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def execute(self, query, params=()):
            self.queries.append(query)
            if query.startswith("SELECT id,owner_id"):
                return FakeCursor()
            class Result:
                rowcount = 1
            return Result()
    raw = FakeConnection()
    monkeypatch.setattr(storage, "connect", lambda: PostgresConnection(raw))
    monkeypatch.setattr(storage, "get_auto_job", lambda job_id, owner_id: {"id": job_id, "owner_id": owner_id})
    claimed = storage.claim_next_auto_job("worker-pg")
    assert claimed["id"] == "job-pg"
    assert any("FOR UPDATE SKIP LOCKED" in query for query in raw.queries)



def test_postgres_connection_uses_structured_settings_without_url_encoding(monkeypatch):
    calls = {}

    class FakePsycopg:
        @staticmethod
        def connect(**kwargs):
            calls.update(kwargs)
            return object()

    class FakeRows:
        dict_row = object()

    import sys
    monkeypatch.setitem(sys.modules, "psycopg", FakePsycopg)
    monkeypatch.setitem(sys.modules, "psycopg.rows", FakeRows)
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_HOST", "db")
    monkeypatch.setenv("DATABASE_PORT", "5432")
    monkeypatch.setenv("DATABASE_NAME", "studio")
    monkeypatch.setenv("DATABASE_USER", "studio-user")
    monkeypatch.setenv("DATABASE_PASSWORD", "p@ss:/with?symbols#safe")

    connection = storage.connect()

    assert isinstance(connection, storage.PostgresConnection)
    assert calls["host"] == "db"
    assert calls["port"] == 5432
    assert calls["dbname"] == "studio"
    assert calls["user"] == "studio-user"
    assert calls["password"] == "p@ss:/with?symbols#safe"



def test_stale_auto_job_recovery_handles_missing_leases_conservatively(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "missing-lease-recovery.db")
    storage.initialize()
    _create_test_auto_job("job-no-lease-safe", "alice", "2026-12-28T10:00:00+00:00")
    _create_test_auto_job("job-no-lease-paid", "alice", "2026-12-28T10:00:01+00:00")
    with storage.connect() as db:
        db.execute("UPDATE auto_studio_jobs SET status='running',stage='planning',lease_expires_at=NULL WHERE id='job-no-lease-safe'")
        db.execute("UPDATE auto_studio_jobs SET status='running',stage='generating_video',lease_expires_at=NULL WHERE id='job-no-lease-paid'")
    report = storage.recover_stale_auto_jobs()
    assert report == {"requeued_before_generation": 1, "interrupted_after_generation_started": 1}
    assert storage.get_auto_job("job-no-lease-safe", "alice")["status"] == "queued"
    assert storage.get_auto_job("job-no-lease-paid", "alice")["status"] == "interrupted"


def test_auto_job_idempotency_is_scoped_to_owner_and_returns_original_job(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "idempotency.db")
    storage.initialize()
    first = storage.create_auto_job({
        "id": "job-first", "owner_id": "alice", "prompt": "Original prompt",
        "style": "cinematic", "output_format": "youtube-short",
        "created_at": "2026-12-28T10:00:00+00:00", "updated_at": "2026-12-28T10:00:00+00:00",
        "idempotency_key": "request-12345678",
    })
    replay = storage.create_auto_job({
        "id": "job-second", "owner_id": "alice", "prompt": "Different retry payload",
        "style": "anime", "output_format": "youtube-video",
        "created_at": "2026-12-28T10:00:01+00:00", "updated_at": "2026-12-28T10:00:01+00:00",
        "idempotency_key": "request-12345678",
    })
    other_owner = storage.create_auto_job({
        "id": "job-bob", "owner_id": "bob", "prompt": "Bob's independent job",
        "style": "cinematic", "output_format": "youtube-short",
        "created_at": "2026-12-28T10:00:02+00:00", "updated_at": "2026-12-28T10:00:02+00:00",
        "idempotency_key": "request-12345678",
    })
    assert first["id"] == replay["id"] == "job-first"
    assert replay["prompt"] == "Original prompt"
    assert other_owner["id"] == "job-bob"
    assert len(storage.list_auto_jobs("alice")) == 1
    assert len(storage.list_auto_jobs("bob")) == 1
