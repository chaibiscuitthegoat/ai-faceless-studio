# AI Faceless Studio

**One Studio. Endless Possibilities.**

A responsive, modular creative workspace for planning and producing faceless content and other digital projects.

## Working foundations

- Responsive Next.js dashboard for desktop and mobile.
- FastAPI backend with health and project endpoints.
- SQLite persistence for locally saved projects.
- AI Director production planning endpoint.
- OpenAI-compatible model adapter configured only through server-side environment variables.
- Clearly labelled deterministic planning fallback when no model provider is configured.\n- Character and World profile builders with reusable visual briefs and continuity rules.
- GitHub Actions workflow for API tests and web production build.

## Run locally

Requirements: Node.js 20+, Python 3.11+.

### API

```bash
cd api
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

### Web app

In a second terminal:

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000.

## AI provider configuration

Set these values in `api/.env`, never in browser code:

```env
AI_BASE_URL=https://your-provider.example/v1
AI_API_KEY=your-secret-key
AI_MODEL=your-model-name
```

The provider must support an OpenAI-compatible `/chat/completions` endpoint and JSON response mode. Without these values, AI Director uses a deterministic starter planner and labels that mode honestly.

## Image Studio configuration

Image Studio uses an OpenAI-compatible Images API adapter. Configure these values in `api/.env` only:

```env
IMAGE_API_BASE_URL=https://your-provider.example/v1
IMAGE_API_KEY=your-secret-key
IMAGE_MODEL=your-image-model
```

The adapter sends `POST /images/generations` with a prompt and square image size. It accepts either a returned `b64_json` image or an image `url`. A provider must support this API contract; this does not automatically connect proprietary Higgsfield, Kling, or Runway APIs. Those need their own adapters.

## Current limitations

Character and World profile builders currently produce structured planning references, not generated character or environment artwork. Media generation beyond the configured Image Studio adapter, YouTube analytics, clipping, game-engine integrations, user accounts, production deployment, and cloud media storage are not yet implemented. Provider-specific media workflows will be added as separate adapters and tested before being labelled operational.


## Runway Video Studio configuration

Animation Studio can submit and check text-to-video tasks through the Runway Developer API. This is separate from the Runway ChatGPT app connection and requires a Developer API key configured only on the API server:

```env
RUNWAYML_API_SECRET=your_runway_developer_api_key
RUNWAY_VIDEO_MODEL=gen4.5
```

The API exposes `GET /api/video/providers`, `POST /api/video/generate`, and `GET /api/video/tasks/{task_id}`. The browser never receives the API key. Generated Runway output URLs are temporary (24–48 hours); durable media storage and project asset management are still required before production launch. Review provider billing and task estimates before generating.

Official references: [Runway text-to-video API](https://docs.dev.runwayml.com/api/) and [task management/output guidance](https://docs.dev.runwayml.com/assets/outputs/).


## Project Asset Library

The first Asset Library milestone stores searchable asset records linked to projects. It exposes:

- `GET /api/assets` (optional `project_id` query parameter)
- `POST /api/assets` for image, video, audio, document, or other asset references

Each record keeps its name, source URL, provider, prompt, project link, timestamp, and optional metadata. The web workspace includes **My Assets** and save actions for generated images and completed Runway clips.

**Storage limitation:** this milestone stores metadata and source URLs, not media bytes. It does not yet copy files into durable object storage. Runway output links can expire, so a saved Runway link is a reference rather than a permanent backup. Cloud object storage (for example, an S3-compatible bucket) is a required follow-up before treating the library as production-safe.
