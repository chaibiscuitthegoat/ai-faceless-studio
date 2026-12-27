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
RUNWAY_OUTPUT_HOSTS=exact-output-host.example
```

The API exposes `GET /api/video/providers`, `POST /api/video/generate`, and `GET /api/video/tasks/{task_id}`. The browser never receives the API key. Generated Runway output URLs are temporary (24–48 hours); durable media storage and project asset management are still required before production launch. Review provider billing and task estimates before generating.

Official references: [Runway text-to-video API](https://docs.dev.runwayml.com/api/) and [task management/output guidance](https://docs.dev.runwayml.com/assets/outputs/).


## Project Asset Library

The first Asset Library milestone stores searchable asset records linked to projects. It exposes:

- `GET /api/assets` (optional `project_id` query parameter)
- `POST /api/assets` for image, video, audio, document, or other asset references

Each record keeps its name, source URL, provider, prompt, project link, timestamp, and optional metadata. The web workspace includes **My Assets** and save actions for generated images and completed Runway clips.

**Storage behavior:** asset records keep metadata and source URLs. Generated image bytes and explicitly archived completed Runway videos can also be copied into durable private object storage when it is configured. Saving a Runway output URL alone remains a temporary reference, not a permanent backup.


## Durable media storage (S3-compatible)

The API can archive generated base64 images into a private S3-compatible bucket. Configure these values in the API server environment (never in `web/.env.local`):

```env
S3_ENDPOINT_URL=https://your-object-storage-endpoint
S3_REGION=auto
S3_BUCKET=your-private-bucket
S3_ACCESS_KEY_ID=your-storage-access-key
S3_SECRET_ACCESS_KEY=your-storage-secret-key
```

For AWS S3, use your bucket's AWS region and leave `S3_ENDPOINT_URL` blank. For an S3-compatible provider, use its endpoint and region settings. Create a **private** bucket; the app generates short-lived signed download links. The API archives generated image data up to 20 MB and associates it with the selected project. If storage is not configured, image generation continues to return the provider result and the UI labels it as not permanently stored.

The storage adapter does not create a bucket or provision credentials. An account owner must create the bucket and configure server-side secrets in the deployment environment. Do not paste storage credentials into chat, commit them to Git, or expose them to browser code. Provider storage and request charges may apply; get the account owner's approval before enabling paid storage.

Current scope: generated image archival is connected. Runway video archival, general user uploads, authentication, quotas, and automated retention policies remain follow-up work; saving a temporary Runway URL is still only a reference.


## Authentication foundation

The API now includes a Supabase Auth JWT verifier in `api/app/auth.py`. It validates asymmetric ES256/RS256 access tokens against the project's JWKS endpoint, issuer, audience, expiry, and subject. Configure `SUPABASE_URL` and (optionally) `SUPABASE_JWT_AUDIENCE` in the API server environment. Never place a Supabase service-role key in browser code.

**Important:** this is the verification foundation only; protected routes and per-user ownership enforcement are the next security step. Do not expose this API publicly as a multi-user service until every project, asset, download, archive, and generation route enforces identity and ownership. Existing SQLite records have no account owner yet and need a deliberate legacy-data migration before account rollout.

## Web sign-in setup

The web app uses Supabase email-link sign-in. Configure `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` in the web deployment environment, and configure the same project URL as `SUPABASE_URL` in the API environment. In Supabase Auth, set the site URL and allowed redirect URLs for the deployed web app and local development. The browser anon key is public; never use a service-role key in the browser.

Saved project and asset API routes now require a verified bearer token and scope reads and writes to the token's `sub`. Existing rows with no owner remain in a legacy/unassigned partition and are not returned to signed-in accounts. They need an explicit owner-approved migration before they can appear in an account. Generation routes that persist or spend provider credits are also authenticated where applicable.

