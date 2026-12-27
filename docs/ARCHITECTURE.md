# Architecture

## Milestone 1 — Foundation

Establish a responsive Next.js + TypeScript web shell and a small FastAPI service. Keep the interface honest about which capabilities are planned versus operational.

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

## Next milestones

1. Project persistence and API configuration.
2. AI Director conversation and workflow planning.
3. Provider adapter contracts and secure credential management.
4. First end-to-end creative workflow, then additional studios.
