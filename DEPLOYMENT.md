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

The preflight checks required configuration, HTTPS public URLs and CORS origins, matching Supabase project URLs, minimum database-password length, misplaced provider secrets, secret-like `NEXT_PUBLIC_*` names that could expose credentials in the browser, and incomplete S3 or Google OAuth settings. The public Supabase anon key remains allowed. It prints variable names and safe warnings only; it never prints secret values. Optional media storage and YouTube OAuth omissions are warnings, while partial configurations are errors.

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
bash scripts/restore-postgres.sh backups/ai-faceless-studio-YYYYMMDDTHHMMSSZ.dump --confirm --confirm-target-db ai_faceless_studio
docker compose up -d api worker
```

Restore requires an explicit target database name, verifies that it matches the configured PostgreSQL database, refuses to run while API or worker containers are running, verifies the checksum, and validates the archive before changing data. It uses PostgreSQL custom-format restore with clean/if-exists options and can replace existing objects; only use a trusted backup during a planned recovery window. Stop API and worker first, confirm the database name carefully, and rehearse the exact procedure against a separate staging database before production recovery. Verify API health, application records and media references before reopening traffic. The scripts do not upload backups off-host, encrypt backup files, schedule jobs, or prove a successful recovery test; configure those operational controls separately.

Back up PostgreSQL regularly and test restoration. Configure external TLS termination, firewall rules, domain routing, log retention, alerting, object-storage lifecycle/backup policies, and secret rotation before public launch. Do not expose PostgreSQL publicly.

## Important limitations

- This Compose stack is a single-host reference deployment, not a highly available production topology.
- It does not provision Supabase, S3, Google OAuth, YouTube API access, Runway, ElevenLabs, or an optional video gateway.
- YouTube publishing remains unavailable until a separate owner-authorized upload OAuth flow is implemented and reviewed.
- Provider generation can incur costs. Keep generation disabled until explicitly approved by the account owner.
- Use HTTPS in production. The sample localhost browser API URL is only for local testing.

## Production HTTPS reverse proxy

The production overlay adds Caddy for automatic HTTPS, removes host-published ports from the API and web containers, and leaves PostgreSQL unpublished. Caddy is the only public application entry point. It routes /api paths to FastAPI and all other paths to Next.js. Docker Compose plugin v2.24 or newer is required for the port reset merge tag.

Before starting, set APP_DOMAIN in the root .env to the real hostname only (no scheme, path or port), point its DNS A/AAAA record to the server, and allow inbound TCP 80/443 (plus UDP 443 for HTTP/3) through host/cloud firewalls. Set NEXT_PUBLIC_API_BASE_URL and CORS_ORIGINS to https:// followed by that same hostname. Set api/.env SUPABASE_URL to the same project as NEXT_PUBLIC_SUPABASE_URL.

Run the production configuration preflight after both environment files are filled:

    python3 scripts/check-production-config.py

It checks required values, the production hostname and same-origin API URL, HTTPS CORS origins, matching Supabase URLs, database-password length, misplaced server secrets, and incomplete S3/Google OAuth settings. Secret values are never printed. It does not verify credential validity, DNS, TLS, network reachability or deployment.

Build and start the HTTPS stack:

    docker compose -f docker-compose.yml -f docker-compose.production.yml config
    docker compose -f docker-compose.yml -f docker-compose.production.yml build
    docker compose -f docker-compose.yml -f docker-compose.production.yml up -d
    docker compose -f docker-compose.yml -f docker-compose.production.yml ps

Check the public app at https://APP_DOMAIN and API info at https://APP_DOMAIN/api. Caddy certificate state is persisted in named volumes. Inspect Caddy logs with:

    docker compose -f docker-compose.yml -f docker-compose.production.yml logs -f caddy

Check API readiness from inside the API container:

    docker compose -f docker-compose.yml -f docker-compose.production.yml exec api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health/ready').read().decode())"

The base docker-compose.yml remains available for local development without the production overlay. A successful Compose validation is not proof of a live deployment; DNS, certificates, server firewall, credentials and service health still require real-environment verification.

### Public production smoke checks

After DNS and HTTPS are working and the API reports ready, run the public smoke check from a machine outside the server:

    BASE_URL=https://your-real-hostname.example bash scripts/smoke-production.sh

The script checks the web root, API liveness, API readiness, and the public /api route. It requires an HTTPS origin only and does not disable certificate verification. A failed readiness check is a deployment blocker to investigate, not a reason to bypass TLS or ignore the status. The script does not authenticate, test paid providers, create media, or publish to YouTube.

### Reverse-proxy browser security headers

Caddy adds baseline response headers on the public HTTPS site:

- HSTS with a one-year max-age (without includeSubDomains).
- MIME sniffing protection and a strict-origin referrer policy.
- Frame denial and a limited Content Security Policy covering frame ancestors, plugins/objects and base URI.
- Removes the upstream Server response header where supported.

This is a baseline, not a complete application security assessment or a comprehensive CSP. The policy intentionally does not set default-src or script-src because the Next.js app may rely on framework-generated assets and scripts; review browser console/network behavior and add a tested application-specific CSP before tightening those directives. HSTS should only be enabled after the hostname is permanently served over HTTPS. Do not enable includeSubDomains or preload unless every affected subdomain is HTTPS-ready and the domain owner has reviewed the implications.

## Dependency maintenance

GitHub Dependabot is configured in `.github/dependabot.yml` to check the API's Python requirements, the web app's npm manifest, Docker dependencies, and GitHub Actions every Monday. It can open bounded update pull requests labelled `dependencies` and `security`; those pull requests must pass the repository CI and receive review before merging. Keep the update cadence enabled in the repository's Dependabot settings.

The web app now has a committed `web/package-lock.json`, generated and verified by a clean `npm ci` install and a successful production build. Web CI uses `npm ci` against that lockfile so package resolution is repeatable. The manifest pins a compatible patched PostCSS override for the transitive Next.js dependency; review this override when upgrading Next.js.

A scheduled and change-triggered dependency audit workflow runs `pip-audit` against API requirements and `npm audit --omit=dev` against the locked web production dependency graph. The current audit run passed both ecosystems after the Python security floor and PostCSS override were updated. Dependabot proposes weekly updates for Python, npm, Docker and GitHub Actions; review each update and require CI plus dependency audit to pass before merging. These checks cover known advisories in the resolved dependencies at scan time, not every supply-chain risk or the deployed runtime.

## Production launch gate

Use [PRODUCTION_LAUNCH_CHECKLIST.md](PRODUCTION_LAUNCH_CHECKLIST.md) as the owner/operator sign-off record. It covers infrastructure, authentication, private media storage, backup recovery, AI provider billing approval, read-only YouTube channel consent, deployment verification and release approval. A green CI run is not a substitute for completing those live checks.

### Backup integrity and freshness audit

Run the read-only audit from the repository root:

```bash
python3 scripts/audit-postgres-backups.py
```

It checks eligible custom-format dump files, verifies each adjacent SHA-256 checksum, and asks `pg_restore --list` to validate archive readability. It reports aggregate counts, newest-backup age and bounded filename-only findings. Exit codes are 0 for a clean audit, 1 for integrity/freshness findings, and 2 for an operational error such as a missing directory or `pg_restore`. It does not connect to PostgreSQL, restore data, delete files, inspect object storage or prove that a restore will succeed.

To enforce a deployment-specific freshness objective or bound the scan:

```bash
python3 scripts/audit-postgres-backups.py --max-age-hours 24
python3 scripts/audit-postgres-backups.py --max-backups 10
```

Choose the freshness threshold and scan scope to match the approved recovery-point objective. A bounded scan explicitly leaves older backups unchecked. Schedule the audit using the operator's approved scheduler and alert on non-zero exit status; the repository does not install a production scheduler or off-host backup destination.
