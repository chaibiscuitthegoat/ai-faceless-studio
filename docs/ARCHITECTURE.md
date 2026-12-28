# Architecture

## AI Director planning

The AI Director exposes a provider-neutral planning endpoint. When configured with an OpenAI-compatible chat-completions endpoint, it asks the model for a structured production blueprint. Without credentials, it uses a clearly identified deterministic starter planner. The fallback is not represented as model-generated AI.

### AI provider environment

Configure these values in `api/.env` (never in frontend environment variables):

- `AI_BASE_URL`: provider API base URL, without the `/chat/completions` suffix.
- `AI_API_KEY`: secret API key.
- `AI_MODEL`: model identifier.

The adapter uses the OpenAI-compatible `POST /chat/completions` contract and requests JSON output. Provider credentials remain server-side.

## Target platform layers

- **Experience:** responsive web/PWA, accessible navigation, project workspace, asset library.
- **Application API:** authentication boundary, projects, jobs, provider registry, orchestration endpoints.
- **Workers:** asynchronous generation, transcription, rendering, and media processing.
- **Persistence:** PostgreSQL for structured records; object storage for media; Redis for queues and transient job state.
- **Provider adapters:** local services and authorized hosted providers behind a common interface.

## Security and reliability

- Store provider credentials only on the server; never commit secrets.
- Validate uploads and enforce file-size/type limits.
- Use explicit user confirmation for publishing, paid generation, destructive changes, and external side effects.
- Track job state and surface progress, failure, and retry behavior.
- Use official APIs and permitted public data sources.

## Planned sequence

1. Project persistence and API configuration.
2. AI Director conversation and workflow planning.
3. Provider adapter contracts and secure credential management.
4. First end-to-end creative workflow, then additional studios.


## Image Studio

The first image-generation integration uses a server-side OpenAI-compatible Images API adapter at `POST /api/image/generate`. Configure `IMAGE_API_BASE_URL`, `IMAGE_API_KEY`, and `IMAGE_MODEL` only in the API server environment. The browser receives the generated image result but never the provider secret.

This generic adapter is not a claim of direct compatibility with proprietary Higgsfield, Kling, or Runway endpoints. Each of those providers needs a dedicated adapter based on its official API contract and account permissions.


## Auto Studio recovery coordination

Auto Studio job execution uses database-backed worker leases and owner-scoped job records. Stale jobs are requeued only when their recorded stage is before media generation; jobs interrupted after generation starts are marked for review so recovery does not silently resubmit potentially billable provider work.

Final MP4 reconstruction after an approved scene retry uses a separate database lease keyed by job ID. The lease is acquired atomically, scoped to the authenticated owner and a unique token, and expires so a crashed worker does not hold the export lock permanently. Only the matching token can release a lease. A concurrent reconciler receives an `in_progress` result instead of rendering or uploading a competing final file.

The final export checkpoint stores a deterministic asset ID and project-scoped storage key, the source-scene fingerprint, and the SHA-256 digest of the validated MP4. Recovery reuses an existing matching asset or verifies previously uploaded bytes before completing asset registration. A mismatched project, key, source-scene list, or checksum fails closed. This is application-level coordination; production PostgreSQL concurrency, crash recovery and object-storage behavior must still be verified in the actual deployment environment.
