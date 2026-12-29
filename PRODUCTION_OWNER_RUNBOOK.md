# Production owner handoff runbook

This runbook is for the adult/authorized account owner or deployment operator who provisions the real hosting, domain, authentication, storage and provider accounts. The application repository does not contain those accounts or their credentials.

**Do not send passwords, API keys, OAuth secrets, recovery codes, private URLs or payment details in chat, issues or commits.** Enter secrets only into the relevant provider's secure dashboard or the server's approved secret manager. Do not bypass an account provider's age or identity requirements.

## Launch sequence

### 1. Assign the infrastructure owner

The authorized owner should:
- Select a supported VPS/host and approve the monthly infrastructure budget.
- Register or select a domain they control.
- Provision a production Supabase project.
- Provision a private S3-compatible object-storage bucket.
- Keep provider billing and any commercial account under the eligible account owner's control.

Do not create public DNS records or deploy until the domain and hosting owner approves the target.

### 2. Prepare the host

The web container uses the Node.js 24 LTS line. Keep CI, local web development and container builds aligned on Node.js 24 when validating a release. The locked Next.js 15 line has a support deadline of 2027-01-31; schedule and test a separate Next.js 16 migration before then rather than combining an unreviewed framework major upgrade with the first production deployment.

On the selected Linux host:
- Install Docker Engine and Docker Compose plugin v2.24 or newer.
- Configure host/cloud firewall rules for inbound TCP 80 and 443 (UDP 443 is optional for HTTP/3).
- Do not expose PostgreSQL port 5432 publicly.
- Configure host monitoring, log retention, resource limits and an operator-controlled backup destination.
- Clone the approved repository revision.

### 3. Configure DNS and environment

The domain owner points the hostname's A/AAAA records to the approved host and confirms DNS propagation.

Create the root `.env` from the deployment guide and `api/.env` from `api/.env.example`. Set the same production hostname consistently in `APP_DOMAIN`, `NEXT_PUBLIC_API_BASE_URL=https://HOSTNAME`, and `CORS_ORIGINS=https://HOSTNAME`. Set `NEXT_PUBLIC_SUPABASE_URL` and API `SUPABASE_URL` to the same Supabase project.

Configure strong unique database credentials, Supabase Auth values and private storage credentials only in the appropriate server-side environment. Browser-visible `NEXT_PUBLIC_*` variables may contain only intentionally public values such as the Supabase anon key. Never put service-role keys, provider secrets or storage secrets in web build arguments.

Keep these gates disabled for initial deployment:
- `STUDIO_PAYMENTS_ENABLED=false`
- `AUTO_STUDIO_GENERATION_ENABLED=false`
- `AUTO_STUDIO_SFX_ENABLED=false`
- `AUTO_STUDIO_MUSIC_ENABLED=false`

Do not enable paid activation by toggling a flag alone. The repository does not currently include a verified merchant checkout/webhook integration. Do not enable billable AI generation until the account owner reviews the provider terms, budget, spend controls and test plan.

### 4. Configure external service settings

In Supabase Auth, configure the exact HTTPS site URL and allowed redirect URLs for the production hostname. Confirm the API uses the same project URL.

Create a private object-storage bucket with public listing and public object access disabled. Use least-privilege credentials. Configure bucket lifecycle, retention and off-host backup policies.

YouTube is optional for initial deployment. If enabled later, the channel owner must approve Google OAuth consent and complete the read-only connection. Daily monitoring also requires an owner-configured scheduler and its server-side secret. The current integration does not publish videos.

### 5. Run preflight and deploy

From the repository root, with both environment files populated on the host:

```bash
python3 scripts/check-production-config.py --strict-production
docker compose -f docker-compose.yml -f docker-compose.production.yml config
docker compose -f docker-compose.yml -f docker-compose.production.yml build
docker compose -f docker-compose.yml -f docker-compose.production.yml up -d
docker compose -f docker-compose.yml -f docker-compose.production.yml ps
```

Strict production preflight requires complete private-storage configuration and a strong admin secret, and rejects payment activation because no verified merchant checkout/webhook integration exists. A pass validates configuration structure and consistency; it does not prove credentials, DNS, TLS, database access, object-storage privacy or provider connectivity.

### 6. Verify the live environment

After DNS resolves and Caddy has obtained a valid certificate:

```bash
BASE_URL=https://YOUR_REAL_HOSTNAME bash scripts/smoke-production.sh
docker compose -f docker-compose.yml -f docker-compose.production.yml logs --tail=200 api worker web caddy
```

The smoke script checks the public web root, API liveness, API readiness and API routing. Then the owner/operator must manually verify:
- Supabase sign-in, redirect and sign-out.
- Two test accounts cannot read each other's projects or assets.
- Private object upload/download works and cross-account access is denied.
- Mobile layouts and browser console/network behavior.
- Backup creation, off-host copy and a restore rehearsal in a separate staging environment.

Do not bypass a failing readiness check or disable TLS verification to make a smoke test pass.

### 7. Release gates

Start with the non-billable application shell and authenticated planning workflows. Enable a billable provider only after the owner approves the provider account, budget, data handling, spend limits and a low-risk end-to-end test. Verify the final MP4 by playback and decode, audio/video synchronization, captions and download permissions before calling a generated video complete.

Payments remain offline until a properly approved merchant account and a server-verified signed webhook flow are implemented and tested. The manual administrator activation endpoint is not payment verification.

### 8. Backups, rollback and incident response

Create a PostgreSQL backup using `bash scripts/backup-postgres.sh`, copy it to encrypted access-controlled off-host storage, and retain multiple generations. Test restore using a separate staging database before relying on it. The restore script requires `--confirm --confirm-target-db <exact-database-name>`, verifies the checksum and archive, checks that the target name matches the configured database, and refuses to run while API or worker containers are active.

For a routine application rollback, deploy a previously reviewed commit/image and run the same health and smoke checks. Do not delete the PostgreSQL volume as a rollback shortcut. For data recovery, stop API/worker writes, follow `DEPLOYMENT.md` restore instructions, verify records and media references, then reopen traffic.

Record the deployed commit, operator, timestamp, smoke result, backup identifier, restore evidence, outstanding risks and rollback reference in `PRODUCTION_LAUNCH_CHECKLIST.md`. Never put credentials, refresh tokens or private signed media URLs in that record.

## What this runbook does not do

It does not provision or pay for hosting, domains, Supabase, object storage or AI providers; it does not create credentials; it does not deploy the application; and it does not certify legal, security or production readiness. Those actions require the authorized account owner and real-environment evidence.

### Backup integrity monitoring

After backups are being created, configure the approved host scheduler to run:

```bash
python3 scripts/audit-postgres-backups.py --max-age-hours 24
```

Adjust the freshness threshold to the approved recovery-point objective. Alert on any non-zero exit status and investigate missing checksums, invalid archives, stale backups or missing local tooling. The audit is read-only and does not prove restore success; retain encrypted off-host copies and perform restore rehearsals against a separate staging database. A bounded scan using `--max-backups` does not inspect older backup generations.


## YouTube OAuth key handling

YouTube OAuth tokens are encrypted in the application database with `YOUTUBE_TOKEN_ENCRYPTION_KEY`. Keep that key in the server's secret manager, separate from the database and backups; never commit it, expose it as a browser variable, or paste it into chat. Losing the key makes existing encrypted channel tokens unreadable and requires affected channel owners to reconnect. Replacing the key without first re-encrypting existing rows also makes those tokens unreadable. For planned rotation, use a reviewed maintenance procedure that decrypts and re-encrypts every connection row with controlled old/new keys, verifies all rows, then switches the active key; do not simply replace the environment value. The current app does not provide an automated key-rotation command. Disconnect removes the owner's stored encrypted token and channel connection record. Google OAuth remains read-only; publishing is not enabled.


### YouTube disconnect and monitoring retention

Disconnecting a YouTube channel disables that owner's scheduled monitoring and deletes the application's cached per-video performance snapshots for that owner. The operation does not affect other owners' connections or snapshots. The owner can reconnect and explicitly enable monitoring again. Disconnecting removes the app's stored encrypted token; for immediate revocation at Google, the channel owner should also remove the app's access from their Google Account security settings. Backups and external provider retention are governed separately by the configured database backup and Google policies.
