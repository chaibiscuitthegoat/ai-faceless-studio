# Deployment guide

This repository includes a Docker Compose reference stack for a single-host deployment:

- PostgreSQL 16 for shared application state.
- FastAPI API container.
- Separate Auto Studio worker container.
- Next.js production web container.
- A persistent Docker volume for PostgreSQL data.

This is a deployment template, not a claim that the application has been deployed or externally penetration-tested.

## Prerequisites

Install Docker Engine and the Docker Compose plugin. Provision Supabase Auth, private S3-compatible media storage, and the external AI/media providers separately. The Compose stack does not create or configure those external accounts.

## Configure secrets

1. Copy `api/.env.example` to `api/.env`.
2. Configure the API-side Supabase, AI, media-storage and provider settings there.
3. Create a root `.env` file containing at least:

```env
POSTGRES_DB=ai_faceless_studio
POSTGRES_USER=studio
POSTGRES_PASSWORD=replace-with-a-long-unique-database-password
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
CORS_ORIGINS=http://localhost:3000
```

The values above are local-development examples. For production, use HTTPS URLs for the API, Supabase project and every CORS origin. Set `api/.env` `SUPABASE_URL` to the same Supabase project as `NEXT_PUBLIC_SUPABASE_URL`. Use a unique database password of at least 24 characters. The Compose stack passes it as a separate PostgreSQL connection parameter, so URI-reserved characters do not need manual percent-encoding.

Browser-visible `NEXT_PUBLIC_*` values are public configuration, never secrets. Do not put service-role keys, provider API keys, OAuth client secrets, or S3 secret keys in the root web build environment. Keep server-side credentials in `api/.env` only.

The API and worker share `api/.env` and the same PostgreSQL database. Keep generation flags disabled until the account owner has reviewed provider billing and explicitly enabled the required features.

### Production configuration preflight

After both environment files are populated with production values, run this from the repository root:

```bash
python3 scripts/check-production-config.py
```

The preflight checks required configuration, HTTPS public URLs and CORS origins, matching Supabase project URLs, minimum database-password length, misplaced provider secrets, and incomplete S3 or Google OAuth settings. It prints variable names and safe warnings only; it never prints secret values. Optional media storage and YouTube OAuth omissions are warnings, while partial configurations are errors.

This check validates file structure and consistency only. It does not test credentials, provider connectivity, domain routing, TLS, database reachability, or security. Do not commit either environment file.

## Start

```bash
docker compose config
docker compose build
docker compose up -d
docker compose ps
```

Check API liveness and readiness:

```bash
curl -fsS http://localhost:8000/health/live
curl -i http://localhost:8000/health/ready
```

Readiness requires the database and Supabase URL configuration. Provider readiness is reported separately; optional providers are not required for process liveness.

## Operations

- API logs: `docker compose logs -f api`
- Worker logs: `docker compose logs -f worker`
- Web logs: `docker compose logs -f web`
- Stop services: `docker compose down`
- Stop without deleting database data: `docker compose down`
- Destructive database-volume removal (only after a verified backup): `docker compose down -v`

### PostgreSQL backup and restore

Run these commands from the repository root while the Compose database is running:

```bash
bash scripts/backup-postgres.sh
```

The script writes a custom-format `.dump` file under `backups/`, restricts local permissions, and writes a SHA-256 checksum beside it. Copy backups off the host to encrypted, access-controlled storage; a backup left only on the same machine does not protect against host loss. Retain multiple generations according to the deployment's recovery requirements.

To restore, first stop API and worker writes, then supply the exact dump path and explicit confirmation:

```bash
docker compose stop api worker
bash scripts/restore-postgres.sh backups/ai-faceless-studio-YYYYMMDDTHHMMSSZ.dump --confirm
docker compose up -d api worker
```

Restore verifies the adjacent checksum and uses PostgreSQL custom-format restore with clean/if-exists options. It changes the configured database and can replace existing objects; only use a trusted backup during a planned recovery window. Verify API health, application records and media references before reopening traffic. The scripts do not upload backups off-host, encrypt backup files, schedule jobs, or prove a successful recovery test; configure those operational controls separately.

Back up PostgreSQL regularly and test restoration. Configure external TLS termination, firewall rules, domain routing, log retention, alerting, object-storage lifecycle/backup policies, and secret rotation before public launch. Do not expose PostgreSQL publicly.

## Important limitations

- This Compose stack is a single-host reference deployment, not a highly available production topology.
- It does not provision Supabase, S3, Google OAuth, YouTube API access, Runway, ElevenLabs, or an optional video gateway.
- YouTube publishing remains unavailable until a separate owner-authorized upload OAuth flow is implemented and reviewed.
- Provider generation can incur costs. Keep generation disabled until explicitly approved by the account owner.
- Use HTTPS in production. The sample localhost browser API URL is only for local testing.
