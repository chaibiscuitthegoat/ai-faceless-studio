# AI Faceless Studio

**One Studio. Endless Possibilities.**

A responsive, modular creative workspace for planning and producing faceless content and other digital projects.

## Current working milestone

- Responsive Next.js dashboard for desktop and mobile.
- FastAPI backend with health endpoint.
- Project creation and project listing endpoints.
- SQLite persistence for locally saved projects.
- AI provider integrations and media generation are not connected yet; the interface labels these as future milestones.

## Run locally

Requirements: Node.js 20+, Python 3.11+.

### 1. Start the API

```bash
cd api
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

API health: http://localhost:8000/health  
Interactive API docs: http://localhost:8000/docs

The API creates `studio.db` automatically in the repository root on first startup.

### 2. Start the web app

In a second terminal:

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000.

## Architecture direction

- `web/`: Next.js App Router, React, TypeScript, responsive workspace.
- `api/`: FastAPI endpoints, validation, project persistence, future orchestration.
- `docs/`: architecture and implementation notes.
- Planned: provider adapters, background jobs, media storage, authentication, analytics, and studio-specific workflows.

## Security principles

- Provider credentials stay server-side and must never be exposed in browser code.
- Use official APIs and authorized data sources.
- Ask for confirmation before publishing, paid generation, or destructive actions.
- Do not label a provider workflow operational until its backend integration has been configured and tested.
