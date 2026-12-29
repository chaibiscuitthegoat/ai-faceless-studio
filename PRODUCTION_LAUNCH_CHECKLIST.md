# Production launch checklist

This checklist is the release gate for a real public deployment. Repository CI passing is necessary, but it does not mean the service is deployed, externally configured, secure, or ready for public users.

Owner handoff: start with [PRODUCTION_OWNER_QUICKSTART.md](PRODUCTION_OWNER_QUICKSTART.md), then follow [PRODUCTION_OWNER_RUNBOOK.md](PRODUCTION_OWNER_RUNBOOK.md). Do not mark a gate complete without real-environment evidence. The current repository audit is in [FINAL_READINESS_AUDIT.md](FINAL_READINESS_AUDIT.md).

## Current repository verification (2026-12-29)

- Latest application/runtime verification: [#870](https://github.com/chaibiscuitthegoat/ai-faceless-studio/actions/runs/52451488881) — API (305 tests), web production build on Node.js 24, deployment configuration and API/worker/web container build all passed. The dependency-security workflow [#24](https://github.com/chaibiscuitthegoat/ai-faceless-studio/actions/runs/52451481439) also passed both Python and npm audits.
- This is repository-level evidence only. All infrastructure, credentials, live-service, backup/restore, provider and real-device checks below remain unchecked until the authorized owner records actual results.
- Payments remain offline; do not enable checkout or paid activation.

- Web containers and CI now use Node.js 24. The locked Next.js 15.5.31 line has an extended support deadline of 2027-01-31; schedule a separate Next.js 16 migration before that date. This is not part of the current production approval.

## 1. Infrastructure owner

- [ ] An authorized account owner has selected and provisioned the production host.
- [ ] The host operating system, Docker Engine and Compose plugin meet the deployment prerequisites.
- [ ] The domain owner has approved the hostname and DNS changes.
- [ ] DNS A/AAAA records resolve to the intended host.
- [ ] Host and cloud firewalls expose only the required public web ports; PostgreSQL is not public.
- [ ] Host monitoring, log retention, alert routing and resource limits are configured.
- [ ] A rollback/recovery operator and maintenance window are identified.

## 2. Authentication and application configuration

- [ ] The owner has provisioned the production Supabase project and reviewed its access policies.
- [ ] Supabase Auth redirect URLs and allowed origins match the real HTTPS hostname.
- [ ] Root and API environment files are created on the host from the examples; neither file is committed.
- [ ] `scripts/check-production-config.py` passes against the production files.
- [ ] The public API URL, Supabase project URLs and CORS origins match the production hostname/project.
- [ ] Production database credentials are unique and meet the configured strength requirements.
- [ ] No service-role key, provider secret, OAuth client secret or storage secret is exposed in browser-visible `NEXT_PUBLIC_*` configuration.

## 3. Private media storage and recovery

- [ ] The owner has provisioned a private S3-compatible bucket and least-privilege credentials.
- [ ] Bucket access is private; public listing and public object access are disabled.
- [ ] API/worker storage configuration is complete and tested with a non-sensitive test object.
- [ ] Object lifecycle, retention, capacity and backup policy are documented.
- [ ] PostgreSQL backups run on an owner-approved schedule and are copied to encrypted off-host storage.
- [ ] `scripts/audit-postgres-backups.py` runs on an owner-approved schedule and alerts on integrity or freshness findings.
- [ ] A restore has been tested in a separate/staging environment and the recovery result recorded.
- [ ] Media backup/restore expectations are tested separately from PostgreSQL metadata recovery.

## 4. AI and media provider activation

- [ ] The account owner has selected the providers and reviewed their terms, data handling and billing.
- [ ] The owner has configured provider credentials only in the server-side API environment/secret manager.
- [ ] Provider spend limits, alerts and usage quotas are configured where available.
- [ ] A low-risk test generation has been explicitly approved by the account owner and verified end-to-end.
- [ ] Auto Studio generation remains disabled until the above approval and configuration are complete.
- [ ] Final output is checked for playback, audio/video sync, captions, file integrity and download/access permissions.

Do not treat ChatGPT-connected provider apps as credentials for the separately hosted website backend.

## 5. YouTube channel connection

- [ ] The channel owner has approved the Google Cloud project, OAuth consent configuration and redirect URI.
- [ ] The channel owner completes OAuth authorization in the application.
- [ ] Read-only channel and analytics access is verified against the correct channel.
- [ ] Trend and channel analytics refresh successfully and respect provider quotas.
- [ ] Any future upload/publishing feature receives a separate scope, consent, implementation and safety review before activation.

The current channel integration is read-only. This checklist does not authorize uploads or publishing.

## 6. Deployment and verification

- [ ] Production Compose configuration validates on the actual host.
- [ ] Caddy obtains and renews a valid certificate for the approved hostname.
- [ ] API, worker, web and database containers report healthy/expected states.
- [ ] `/health/live` and `/health/ready` return successful responses.
- [ ] The public smoke script passes from a machine outside the host:
  `BASE_URL=https://your-real-hostname.example bash scripts/smoke-production.sh`
- [ ] Authentication, account isolation, project/asset access and logout are manually tested with test accounts.
- [ ] Private media upload, retrieval and access denial for another account are verified.
- [ ] Browser console, network errors, CORS, security headers and mobile layouts are reviewed.
- [ ] Monitoring, alerts, backups, restore procedure, incident contact and rollback are confirmed.

## 7. Release approval

- [ ] All mandatory checks above are evidenced in the release record.
- [ ] Open security/dependency alerts and Dependabot pull requests are reviewed.
- [ ] The account owner approves production activation and any billable provider use.
- [ ] The channel owner separately approves any YouTube publishing capability.
- [ ] The release operator records deployment version, timestamp, smoke-test result and rollback reference.

## What repository automation can and cannot prove

CI currently runs API tests, a web production build, deployment-script/configuration tests, Caddy configuration validation and container builds. Dependency audit automation checks known advisories in the resolved Python and web production dependency graphs.

These automated checks do not prove live DNS/TLS, real credentials, Supabase policies, object-storage privacy, external provider connectivity, billing approval, YouTube channel consent, successful media generation, backup recovery, penetration-test status or production availability. Those require owner-controlled infrastructure and real-environment verification.


## 8. Release evidence record

Complete this section during the real deployment; do not fill it with CI-only assumptions.

- Release commit SHA:
- Deployment environment and hostname:
- Deployment operator / approving account owner:
- Deployment timestamp (UTC):
- CI workflow run URL and result:
- Production preflight result and timestamp:
- DNS and TLS verification result:
- Supabase Auth and account-isolation test result:
- Private-storage upload, download and cross-account denial result:
- Auto Studio provider approval reference and low-risk end-to-end output asset ID:
- Final MP4 playback, decode, audio and caption review result:
- YouTube OAuth owner-consent and read-only analytics verification result:
- PostgreSQL backup identifier and checksum:
- Staging restore verification result:
- Monitoring / alert destination:
- Rollback procedure and operator:
- Outstanding risks accepted by the owner:

A blank field means the corresponding release evidence has not yet been recorded. Never place credentials, refresh tokens, private download URLs, or personal account data in this record.
