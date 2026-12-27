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
