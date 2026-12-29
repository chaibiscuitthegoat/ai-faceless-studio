# Auto Studio Job Recovery Runbook

This runbook is for an authorized adult operator of a deployed AI Faceless Studio instance. It describes a **manual, evidence-first** recovery process. It does not authorize automatic retries, provider cancellation, payment changes, or deletion of customer data.

## Safety rules

1. Do not retry a job merely because its worker heartbeat or lease expired. The external provider may still be rendering.
2. Do not create a replacement job until the original provider task has been checked and its final state is known.
3. Preserve the original job ID, provider task ID, timestamps, and sanitized error category for the incident record.
4. Never copy access tokens, signed media URLs, credentials, database connection strings, or customer prompts into tickets or chat.
5. Do not manually edit job status or lease fields in the database. Use supported application operations only.
6. Keep payments and paid provider generation disabled unless the authorized account owner has completed the separate production approval process.

## 1. Triage

1. Open the admin-only `GET /api/admin/operations/health` snapshot from a trusted operator environment.
2. Review database connectivity, queue counts, worker heartbeat freshness, and configuration flags.
3. Review the affected account's owner-scoped operations summary and alert codes.
4. Record the incident start time and whether the problem affects one job, one account, or the whole service.
5. If the database is unavailable, stop recovery actions until connectivity is restored. Do not manipulate job rows while the database is unhealthy.

## 2. Queued job with no active worker

- Confirm the worker process is expected to be running in the current deployment.
- Check deployment health, worker logs, database connectivity, and recent restarts.
- Restore the worker service using the deployment platform's normal operator procedure.
- Confirm a fresh worker heartbeat appears and the queue begins to drain.
- Do not enqueue duplicate jobs to compensate for a stalled queue.

## 3. Running job with an expired lease

Treat this as **ambiguous**, not failed.

1. Capture the application job ID and provider task reference from authorized operational records.
2. Check the configured provider's task status using the provider's official operator interface.
3. If the provider reports queued or running, leave the application job untouched and continue monitoring.
4. If the provider reports success, verify the expected output exists in private storage and is associated with the correct account/job before considering the workflow complete.
5. If the provider reports a definitive failure, retain the failure evidence and use the product's supported retry path only after confirming that it is safe and idempotent.
6. If the provider status is unknown or unavailable, do not retry. Escalate to the service owner/provider support and re-check later.

## 4. Interrupted export or missing final media

- Confirm the source job and scene outputs are still present.
- Check private-storage health and the read-only media integrity audit.
- Distinguish a missing object (definitive 404) from access denied, throttling, or storage outage. Non-404 storage errors are not proof that an object is missing.
- Do not delete partial output or source assets during triage.
- Rebuild or export only through a supported application workflow after confirming provider completion and source availability.
- Verify the final file can be accessed by its owner through the normal authenticated application flow.

## 5. Database or storage outage

- Pause manual retries and avoid changing job state.
- Restore the dependency using its provider's incident procedure.
- Confirm connectivity with the health snapshot.
- Run the private media integrity audit in read-only mode after storage recovery.
- Compare affected job records and output references before resuming normal processing.

## 6. Closeout checklist

- [ ] Root cause and impact are documented without secrets or private prompts.
- [ ] Provider task state is known for every affected generation.
- [ ] No duplicate provider task or duplicate paid generation was created.
- [ ] Final output is verified in private storage and is owner-accessible.
- [ ] Queue and worker health return to normal.
- [ ] Any customer-facing status is accurate and does not claim completion before output verification.
- [ ] Follow-up prevention work is recorded.

## What this runbook does not do

This document does not perform recovery, inspect live provider tasks, guarantee output restoration, or authorize a retry. The current health endpoint is a configuration and database/worker snapshot; it does not probe external provider APIs or read media objects. Recovery remains a deliberate operator decision.
