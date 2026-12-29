# AI Faceless Studio

**One Studio. Endless Possibilities.**

A responsive, modular creative workspace for planning and producing faceless content and other digital projects.

## Current product capabilities

- Responsive Next.js workspace for desktop and mobile, backed by a FastAPI application.
- Authenticated, owner-scoped projects, conversations, assets, folders, production boards and media workflows.
- AI Director and Chat Studio with explicit provider readiness and deterministic fallback states when no model is configured.
- Image and Design Studio, Character and World continuity references, Storyboard workflows, Audio Studio, Video/Animation Studio and a persistent Production Pipeline.
- Auto Studio asynchronous prompt-to-video orchestration: creative planning, scene generation, private archival, narration/audio mixing where configured, MP4 assembly, technical quality checks, and interrupted-job recovery.
- YouTube Channel Intelligence with owner-authorized read-only analytics, trend research, title suggestions, daily monitoring hooks and the AI Channel Brain.
- Production deployment configuration, health/smoke checks, security preflight, backup/restore scripts and GitHub Actions CI.

**Important:** these are implemented repository capabilities, not proof that external services are configured or live. AI providers, private storage, Supabase, Google OAuth, production hosting and scheduled monitoring require owner-controlled setup. Paid generation is disabled until explicitly enabled by the account owner. YouTube access is read-only; publishing is not available.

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

## Audio and Video Studio

Audio Studio now supports an OpenAI-compatible text-to-speech adapter in addition to its scene-by-scene production planner. Configure these values in the API server environment only:

```env
AUDIO_API_BASE_URL=https://your-provider.example/v1
AUDIO_API_KEY=your-secret-key
AUDIO_TTS_MODEL=your-tts-model
```

- `GET /api/audio/status` reports safe provider readiness metadata without credentials.
- `POST /api/audio/synthesize` generates narration audio using the configured `/audio/speech` endpoint. Requests require authentication and support MP3, WAV, Opus, AAC, and FLAC response formats where the provider supports them.
- `POST /api/audio/subtitles` exports editable SRT captions from storyboard or audio-plan narration. Auto Studio first uses measured scene timing; this remains an estimate unless word alignment is enabled.
- Optional word-level timing: set `AUDIO_ALIGNMENT_MODEL` to an OpenAI-compatible transcription model that supports `/audio/transcriptions`, `verbose_json`, and `timestamp_granularities[]=word`. Auto Studio then aligns captions to the generated narration audio. If the endpoint is unavailable or returns no valid word timestamps, it safely falls back to scene-estimated captions and records the alignment outcome in the job details.
- Auto Studio measures generated narration duration with FFmpeg. If the voiceover runs longer than the visual timeline, the renderer extends the final frame to avoid cutting off spoken content; shorter narration is padded to the visual timeline. The job report records the measured durations and synchronization action.
- Scene-by-scene narration pacing analysis compares each scene's narration word count with its measured clip duration, flags dense passages, and recommends preserving visual breathing room. It is a planning estimate; measured audio duration and optional word-level alignment take precedence.
- If private S3-compatible storage is configured, synthesized narration is archived as an owner-scoped audio asset. Otherwise it is returned for session playback and is not claimed to be permanently saved.
- Provider credentials are never sent to the browser. Text-to-speech requests may incur provider charges; confirm account-owner approval before enabling a paid provider.

Video Studio continues to use the authenticated Runway Developer API workflow: submit a selected animation shot, edit its prompt before submission, check task status, preview the provider output, and archive completed MP4 output to private storage. Runway output URLs remain temporary unless explicitly archived. The ChatGPT Runway app connection does not configure the website's Developer API credentials.

## Auto Studio — prompt-to-finished-video workflow

Auto Studio is designed so the creator can provide a brief, visual style and output format without needing to use the optional manual Editing Studio. The asynchronous job workflow can plan 4–8 scenes, submit configured video-generation tasks, archive completed scene outputs to private project storage, assemble the timeline, mix configured narration/music/effects, validate the final MP4 and expose a download link.

The workflow persists progress, provider task IDs and archive checkpoints. Owner-scoped reconciliation can recover already-generated provider outputs and interrupted final exports without intentionally submitting duplicate generation tasks. A technical MP4 validation and full decode pass must succeed before an export is marked complete.

**Activation requirements:** provider credentials, private S3-compatible storage and AUTO_STUDIO_GENERATION_ENABLED=true must be configured on the API server after account-owner approval. Optional narration, sound effects, music and sampled visual review have separate provider/configuration requirements and opt-in gates. Without required services, Auto Studio cannot produce a real finished video; it must report setup or failure rather than pretend a blueprint is a rendered output.

## Creative Production Pipeline

The Production Pipeline connects saved projects and media into a persistent production board.

- Open **Production Pipeline**, choose a project, and create a scene/task timeline.
- Each timeline item supports scene order, description, duration, transition, narration, progress status, and links to saved My Assets items.
- Track overall production status and keep project-level production notes.
- Boards are saved per project and scoped to the signed-in owner. The API rejects foreign projects and assets.
- Endpoints: `GET /api/projects/{project_id}/production` and `PUT /api/projects/{project_id}/production`.
- The timeline is a production tracker and export-preparation foundation. The separate Auto Studio workflow and authenticated render endpoints provide automated scene assembly and MP4 export; this board itself is not a full nonlinear multitrack editor.

## Plans, usage limits and optional PRO trial

The API enforces video-generation quotas server-side across Auto Studio, Video Studio and approved scene retries. The default Free plan includes **3 video submissions per 30-day period**; planning-only blueprints and rendering previously generated assets do not consume a video-generation allowance. A signed-in user can explicitly start a **7-day Trial**; it is single-use, does not require payment details, and returns to Free at expiry without an automatic paid conversion. Trial and paid plan notifications are stored per account.

The Plans & Usage workspace offers four choices: **Trial, Jupiter, Saturn and Neptune**. Jupiter, Saturn and Neptune are paid-tier names only; their video limits and billing periods remain unconfigured until an administrator sets them. No prices are invented and no checkout, recurring billing or automatic charge is enabled.

Administrator configuration requires the API environment variable `STUDIO_ADMIN_SECRET` and a bearer token:
- `PUT /api/admin/entitlements/plan-limits` — set a plan's `video_limit`, `period_days`, `trial_days` and `enabled`.
- `POST /api/admin/entitlements/activate-paid` — manually activate a paid tier after an authorized administrator has independently verified payment and supplies its reference. This is an administrator attestation, not an integrated payment gateway.

Authenticated user endpoints:
- `GET /api/entitlements` — current tier and usage.
- `POST /api/entitlements/trial/accept` — explicitly accept the optional trial.
- `POST /api/entitlements/upgrade-request` — request Jupiter, Saturn or Neptune; this does not activate access or charge the user.
- `GET /api/entitlements/notifications` — account plan notifications.

Paid tier activation is deliberately unavailable to ordinary users. Configure a strong, private admin secret on the API host; never put it in browser environment variables. For any eventual payment gateway, use a server-side signed webhook and independently verify provider events before activating access. Account-owner/guardian approval is required before configuring commercial services or payment accounts.

## Current limitations and deployment boundary

The repository contains substantial Auto Studio orchestration, scene generation adapters, private-media archival, FFmpeg final rendering, YouTube read-only channel intelligence, worker recovery, and production deployment tooling. These capabilities are configuration-dependent: they do not become live merely because their code and CI tests exist. A real deployment still needs owner-provisioned infrastructure, Supabase and private object-storage configuration, approved provider credentials, Google OAuth consent and channel authorization, and end-to-end validation against those services. YouTube publishing is not available. Character/world continuity is reference-guided and cannot guarantee identical generated characters or locations. Layer-based design editing, advanced clipping, and game-engine integrations remain outside the current shipped scope.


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

Current scope: generated image archival and explicit Runway video archival are connected. General user uploads, quotas, and automated retention policies remain follow-up work; saving a temporary Runway URL alone is still only a reference.


## Authentication foundation

The API now includes a Supabase Auth JWT verifier in `api/app/auth.py`. It validates asymmetric ES256/RS256 access tokens against the project's JWKS endpoint, issuer, audience, expiry, and subject. Configure `SUPABASE_URL` and (optionally) `SUPABASE_JWT_AUDIENCE` in the API server environment. Never place a Supabase service-role key in browser code.

Protected project and asset reads, edits, downloads, and saved-media operations require a verified bearer token and enforce per-user ownership. Generation and video-task routes that can incur provider usage are authenticated. Configure the Supabase values before enabling multi-user deployment. Existing SQLite rows with no owner remain isolated and are never automatically assigned to the first account that signs in.

## Web sign-in setup

The web app uses Supabase email-link sign-in. Configure `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` in the web deployment environment, and configure the same project URL as `SUPABASE_URL` in the API environment. In Supabase Auth, set the site URL and allowed redirect URLs for the deployed web app and local development. The browser anon key is public; never use a service-role key in the browser.

Saved project and asset API routes now require a verified bearer token and scope reads and writes to the token's `sub`. Existing rows with no owner remain in a legacy/unassigned partition and are not returned to signed-in accounts. Use the explicit migration script below only after confirming which account owns each selected record.


## Legacy data ownership migration

Legacy SQLite projects and assets are intentionally hidden from signed-in accounts until an owner explicitly assigns them. The migration tool is **dry-run by default**, accepts exact project and asset IDs, refuses already-owned records and unsafe asset/project combinations, and creates a database backup before applying changes.

Run from the `api/` directory after stopping the API so the database is not being written concurrently:

```bash
python -m scripts.migrate_legacy_ownership --owner-id SUPABASE_AUTH_USER_UUID --project-id PROJECT_UUID --asset-id ASSET_UUID
```

Review the printed preview. To apply the exact same selection:

```bash
python -m scripts.migrate_legacy_ownership --owner-id SUPABASE_AUTH_USER_UUID --project-id PROJECT_UUID --asset-id ASSET_UUID --apply
```

Repeat `--project-id` and `--asset-id` for each selected record. Omit the option type if no records of that type are being migrated. The script stores a timestamped `.bak` copy beside the SQLite database before updating ownership. Keep that backup securely. Do not run a migration for records unless the account owner has confirmed their ownership; do not use a shared or guessed user ID. For managed production databases, use a reviewed maintenance procedure and a database backup instead of running this local SQLite script.


## Asset deletion and private storage cleanup

The My Assets screen provides a confirmation step before deletion. The authenticated `DELETE /api/assets/{asset_id}` route only looks up assets owned by the caller. For private generated media, it validates that the stored object key is under the generated-media namespace, matches the asset's own ID, and matches the configured bucket before deleting the object. The database row is removed only after object deletion succeeds. If storage is unavailable or deletion fails, the asset record remains so the operation can be retried. External source references remove only the library record; the remote source is not deleted.

Project deletion is different: it preserves assets and unassigns them. Deleting an asset is permanent for private stored media. Signed URLs already issued before deletion may remain usable until their short expiry; use short signed URL lifetimes and private buckets.


## Image and Design Studio

The authenticated Image Studio supports configurable OpenAI-compatible image generation, six art-direction presets (cinematic, editorial, illustration, photorealistic, 3D, minimal), and square/portrait/landscape canvas sizes. Design Studio adds starter compositions for social campaign visuals, poster concepts, and landscape covers. Character and world references are incorporated into the generation prompt when supplied.

- `GET /api/image/status` reports safe provider readiness metadata only.
- `POST /api/image/generate` accepts prompt, size, style, optional project and continuity references.
- Generated HTTPS provider URLs are recorded as owner-scoped My Assets references; provider-hosted URLs may expire.
- Base64 image output is archived to private object storage when S3-compatible storage is configured. Without private storage, base64 output is temporary and is not represented as permanently saved.
- Image generation requires server-side `IMAGE_API_BASE_URL`, `IMAGE_API_KEY`, and `IMAGE_MODEL`. Never place provider credentials in the browser or source control.

The design presets create image-generation art direction, not editable vector layers or finished typography. Dedicated layer-based design editing, inpainting, outpainting, and upscaling remain future work.

## My Assets: folders and library management

The authenticated Asset Library supports owner-private folders, folder rename/delete, asset tags, favorites, sorting, type/project/folder filters, text search, thumbnail previews, and bulk organization. Bulk operations support moving selected assets between folders, assigning projects, favoriting, and deleting selected records. Private image previews use short-lived signed URLs; previews are not made public.

New authenticated API routes:

- `GET /api/asset-folders`, `POST /api/asset-folders`
- `PATCH /api/asset-folders/{folder_id}`, `DELETE /api/asset-folders/{folder_id}`
- `GET /api/assets/stats`
- `GET /api/assets/{asset_id}/preview`
- `PATCH /api/assets/bulk-update`

Deleting a folder only moves its assets to Unfiled; it never deletes asset records or stored media. Bulk asset deletion uses the existing owner-scoped deletion path, including private-object safety validation. Folder names are unique per account (case-insensitive). Existing assets receive a null folder, no tags, and a non-favorite state through an additive SQLite migration.

Library storage totals are estimates based on recorded media byte sizes. External files and provider URLs are not included unless their size metadata is known. Duplicate detection compares matching stored object keys, content hashes, or source URLs; it only flags possible duplicates and does not automatically remove anything.


## Phase 3: Chat Studio

Chat Studio adds authenticated, private conversations to the workspace. Conversation history and messages are stored in the application database and scoped to the signed-in user.

API routes:

- `GET /api/chat/conversations` — list the current user's conversations.
- `POST /api/chat/conversations` — create a conversation.
- `GET /api/chat/conversations/{conversation_id}` — retrieve a conversation and its messages.
- `POST /api/chat/conversations/{conversation_id}/messages` — save a user message and request an assistant reply.
- `DELETE /api/chat/conversations/{conversation_id}` — delete a conversation and its messages.

Chat uses the configured OpenAI-compatible provider through the server-side `AI_BASE_URL`, `AI_API_KEY`, and `AI_MODEL` settings. The browser never receives the provider key. Without provider configuration, Chat Studio explicitly labels its limited response mode as `starter-chat`; this is not represented as a full AI model response. Provider-backed chat uses a concise creative-copilot system prompt and the latest 20 messages as context. Individual message size is limited to 12,000 characters and assistant output is capped before storage.

Chat history is private to the authenticated owner. The workspace provides a responsive conversation list, message view, starter prompts, and a mobile-friendly composer. `GET /api/chat/status` exposes only safe readiness metadata (configured flag, provider family, and model name); it never returns the API key or provider URL. The Chat Studio header displays whether a provider is configured. Without all three server-side settings, the API returns an explicit setup notice instead of echoing the user's prompt or pretending that a model answered. Provider-backed chat sends the system prompt plus at most the latest 20 messages. Direct one-click handoff to each studio and streaming responses remain future enhancements.
\n## Phase 6 — Storyboard and continuity workflows

- Character and World Studio profiles can be saved to an owned project and reused across generation workflows.
- Storyboard generation accepts a project ID and loads its saved character/world references on the server, rather than relying only on browser-provided context.
- `POST /api/storyboard/scene-image` generates a single frame for a selected storyboard scene, adds approved continuity guidance, and registers the output in My Assets. Frames are generated individually to keep provider usage explicit.
- Character Studio can create a reference-sheet image; World Studio can create an environment reference image. These use the configured Image Studio provider and can be archived in private storage.
- Durable image archival requires the existing private S3-compatible storage configuration. Provider-hosted URLs may expire.
- Scene-frame generation uses the configured image provider and may consume provider credits. Enable paid generation only with account-owner approval.
- Visual consistency is prompt/reference-guided; it does not guarantee pixel-identical characters or locations. Stronger reference-image conditioning depends on the selected image provider's support.


## Phase 8 — Final MP4 rendering and export

The authenticated `POST /api/projects/{project_id}/render` route assembles already-archived project video clips into a real MP4 using the bundled FFmpeg runtime (`imageio-ffmpeg`). It can optionally replace the clip audio with one archived narration track, normalizes clips to landscape 16:9 or portrait 9:16, and stores the result as a durable owner-scoped My Assets video with a short-lived download URL.

- Inputs must be video assets archived under the selected project's private `projects/{project_id}/videos/` prefix. Optional narration must be a private audio asset under that project's audio prefix.
- The endpoint rejects foreign-owner assets, assets from other projects, and external/temporary provider URLs.
- Limits: 1–20 clips, 1 GB combined video input, 200 MB narration input, and a 15-minute FFmpeg timeout per render stage.
- Requires configured S3-compatible private storage and the `imageio-ffmpeg` package. The renderer runs on the API server; production deployments should provide adequate CPU, memory, temporary disk, and request timeout capacity.
- This manual project-render endpoint is synchronous and does not provide a durable asynchronous render queue. It normalizes dimensions/frame rate and supports hard cuts, fade-ups, and true FFmpeg cross-dissolves. The separate Auto Studio workflow measures source clip durations, overlaps adjacent scenes with cross-dissolves, and aligns scene sound effects and music timing to the resulting edit timeline. Auto Studio supports measured scene-aware subtitle estimates, automatic background-music ducking under narration, and advisory black-gap/freeze/audio-level checks. The current workflow does not yet implement caption burn-in, waveform/phoneme forced alignment, or a full multitrack audio editor.
- Auto Studio now has a separate asynchronous scene-generation, archival, audio-mixing, validation, recovery, and final-export workflow. It is designed to deliver a finished MP4 without requiring the optional manual Editing Studio, provided the required providers and private storage are configured and enabled.


## YouTube Channel Intelligence (read-only)

The YouTube workspace connects a channel using Google OAuth with the read-only
`youtube.readonly` and `yt-analytics.readonly` scopes. It can display channel
statistics, recent uploads, 28-day YouTube Analytics reports, public topic/video
trend research, and AI title suggestions grounded in the channel's recent title style.
Title suggestions are original recommendations, not copied titles or performance
guarantees. No upload, edit, comment, or delete scope is requested.

Configure these values on the API server (never in browser code):

```env
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=https://YOUR_API_HOST/api/youtube/oauth/callback
YOUTUBE_TOKEN_ENCRYPTION_KEY=
YOUTUBE_OAUTH_STATE_SECRET=
YOUTUBE_DATA_API_KEY=
YOUTUBE_APP_RETURN_URL=https://YOUR_WEB_APP
```

Generate a Fernet key for `YOUTUBE_TOKEN_ENCRYPTION_KEY` using
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
and a long random secret for `YOUTUBE_OAUTH_STATE_SECRET`. In Google Cloud Console,
enable YouTube Data API v3 and YouTube Analytics API, configure the OAuth consent
screen, and register the exact redirect URI. Google may require app verification
or test-user configuration. The OAuth callback is bound to the signed-in app user
using a short-lived signed state value; refresh tokens are encrypted at rest.
Do not commit credentials or share them in chat. Public trend search also requires
a YouTube Data API key and consumes that project's quota.

Endpoints: `GET /api/youtube/status`, `GET /api/youtube/connect`,
`GET /api/youtube/oauth/callback`, `GET /api/youtube/overview`,
`POST /api/youtube/trends`, `POST /api/youtube/title-ideas`,
`GET /api/youtube/content-performance`, and `DELETE /api/youtube/connection`. All user data endpoints are owner-scoped.
The integration remains read-only. Owners can now explicitly opt in to daily
monitoring from the YouTube Intelligence screen. The deployment must configure
`YOUTUBE_MONITOR_CRON_SECRET` and call
`POST /api/internal/youtube-monitor/run` once per day with
`Authorization: Bearer YOUR_CRON_SECRET`. The endpoint processes only opted-in
connected channels, enforces a 23-hour per-channel interval to reduce duplicate
runs, and records the last attempt, success, or short error status. Owner settings
are available at `GET /api/youtube/monitoring` and can be changed with
`PUT /api/youtube/monitoring` and `{"enabled":true|false}`. Disabling monitoring
stops future scheduled refreshes; disconnecting the channel also makes future
refreshes fail safely. The cron secret must remain in the scheduler/server
environment and must never be placed in browser code or committed to source
control. A deployment scheduler is not provisioned by this repository, so daily
checks will not run until the account owner configures one. The authenticated
`GET /api/youtube/insights?days=30` endpoint returns daily tracked-video totals,
per-video changes, top-viewed videos, and a descriptive title-style profile based
on the owner's own top-viewed titles. The dashboard displays this history and
profile. This is a snapshot-based view, not a complete lifetime export from
YouTube Analytics. The `GET /api/youtube/content-performance?days=28&limit=20`
endpoint adds per-video views, watch minutes, average view duration, average
view percentage, subscribers gained, likes, comments and shares. It uses the
connected channel owner’s Analytics report and owner-scoped snapshot titles;
unsupported or unavailable report access is reported without exposing tokens.
These metrics are descriptive and do not establish why a video performed well.


## AI Channel Brain

The authenticated `GET /api/youtube/brain` endpoint builds a private, owner-scoped creative context from the connected channel's own YouTube snapshot history. It summarizes observed title patterns, recurring terms, tracked-video examples, and cautious recommendations. The context is automatically supplied to authenticated AI Director planning, YouTube title suggestions, and Auto Studio planning when the channel is connected and snapshots are available. If the channel is disconnected or history is not yet available, these workflows continue without channel context.

The Channel Brain does not claim causal performance insights: view changes are comparisons between observations, not proof that a topic or title caused growth. It uses the creator's own metadata as high-level inspiration and instructs generation to remain original rather than copying titles or scripts. Public trend search remains a separate discovery signal. The dashboard shows when channel context is ready and when a refresh is needed.

## Auto Studio asynchronous production runner

The authenticated `POST /api/auto/jobs` endpoint starts an asynchronous production
job. The job creates an owned project and production board, generates 4–8
video scenes through Runway, archives each completed MP4 in private project storage,
and assembles a final MP4 using the existing FFmpeg renderer. The UI polls
`GET /api/auto/jobs/{job_id}` and displays persisted stage/progress, completed
scene count, failures, and the final download link. `GET /api/auto/jobs` lists
the signed-in user's recent jobs.

**Provider usage is disabled by default.** The account owner must explicitly set
`AUTO_STUDIO_GENERATION_ENABLED=true` after reviewing provider billing/credits.
The runner also requires `RUNWAYML_API_SECRET`, `RUNWAY_OUTPUT_HOSTS`, and
configured private S3-compatible storage. Do not put secrets in the browser or
commit them. Starting a job can consume provider credits. The job database persists status, provider task identifiers, archive checkpoints, and final-export recovery metadata. A durable queue and dedicated worker process are available, with PostgreSQL-backed multi-worker claiming. Configure the API and workers against the same supported database and private storage before using this topology in production.

The manual Production Pipeline renderer also accepts an optional archived
background-music asset from the same project. It loops the selected music to the
video duration and mixes it at a restrained level beneath narration. The music
track must be an owner-owned audio asset archived under the project's private
audio storage prefix. This is a user-selected soundtrack, not AI music generation.

Auto Studio creates a per-scene sound-design cue sheet (foley, ambience,
transition, and impact suggestions) and saves it as a private JSON document in
My Assets. Optional generated sound effects use the ElevenLabs sound-generation
API and are mixed into the final MP4 at each scene's start, with a restrained
gain. Generation is disabled by default: the account owner must set
AUTO_STUDIO_SFX_ENABLED=true and ELEVENLABS_API_KEY on the API server after
reviewing provider billing. At most one selected cue per scene (up to four in
the current workflow) is generated. Without this opt-in, the cue sheet remains
production guidance only and no sound-effect generation request is sent.

Auto Studio can also compose an original instrumental score with the ElevenLabs
Music API (Music v2.5 by default). The score prompt incorporates the creator brief,
visual style, and scene progression; the generated track is archived as a private
audio asset and mixed beneath narration and effects. This is also disabled by
default. The account owner must separately set AUTO_STUDIO_MUSIC_ENABLED=true
alongside ELEVENLABS_API_KEY after reviewing provider billing. The generated
score is a single evolving track, not independently composed stems or
frame-accurate adaptive music.

Current scope: 4–8 planned video scenes, sequential provider polling, private
archival, and FFmpeg MP4 assembly with the configured fade-in scene treatment. When the AI chat provider is configured,
Auto Studio drafts an original voiceover script. When the text-to-speech provider
is also configured, it synthesizes narration and mixes it into the final MP4.
Auto Studio creates an editable SRT file and embeds a soft subtitle track in the
MP4; subtitle timing is estimated from text and should be reviewed. If either
optional provider is unavailable, the video can still complete without generated
voice audio (and scene-description captions may be used). Caption burn-in and waveform/phoneme forced alignment are not included. Durable queue recovery, conservative provider-task reconciliation, interrupted scene/final-export recovery, and YouTube read-only intelligence are implemented. YouTube publishing is not included. Image-set output is not supported.


### Prompt fidelity and final-output quality checks

AI Director treats the creator brief as a specification and validates the structure
of its returned plan. Auto Studio requires a configured AI planner, checks for
4–8 sufficiently detailed chronological scene directions before requesting video
generation, and carries the original brief and continuity constraints into each
scene prompt. Weak plans are rejected before any video-generation request is made.

Before a job is marked complete, Auto Studio runs a final MP4 technical quality
check: container signature, non-trivial file size, and a full FFmpeg decode pass.
The result is saved in the job's `quality_report` metadata. A failed decode prevents
the final asset from being marked complete.

An optional sampled visual review is available behind the separate server-side
`AUTO_STUDIO_VISUAL_REVIEW_ENABLED=true` gate and requires `AI_VISION_MODEL` in
addition to the existing AI provider settings. It extracts three representative
frames per generated scene (approximately 15%, 50%, and 85% of the clip) and asks
the configured vision-capable model for advisory brief-alignment findings. The
report is saved in the Auto Studio job's `visual_review` metadata and includes a
targeted retry plan for scenes marked `needs_attention`. Review is disabled by
default, may incur provider charges when enabled, and must only be enabled after
the account owner verifies image-input support and reviews billing. Sparse samples
cannot verify every moment or prove motion between frames; uncertain findings are
valid. A retry plan is only a recommendation until the signed-in project owner explicitly approves a specific flagged scene in Auto Studio. The approval endpoint accepts only scenes in that job's review plan, checks job ownership and the generation opt-in, and submits one scene retry; it never retries automatically or in batches. A successful replacement is saved to the project production board and My Assets. After a successful scene retry, Auto Studio rebuilds the final MP4 from the updated scene list, preserves the previous mixed audio track and editable SRT when available, and runs the normal full-decode technical quality check. If rebuilding fails, the replacement scene remains saved and the job reports that the final export needs attention. The UI warns that provider usage may consume credits before approval. Human review remains recommended
for factual accuracy, visual details, captions, and creative fit.


## Semantic quality gate for approved scene replacements

When sampled visual review is enabled, an explicitly approved scene retry is not accepted into a new final MP4 immediately. Auto Studio re-reviews the complete updated scene sequence against the original creator brief before rebuilding the export. The review returns per-requirement coverage (satisfied, missing, or uncertain), cross-scene continuity observations, an overall assessment, and an export recommendation.

- A clear missing requirement or contradiction blocks the rebuilt export.
- Inconclusive sampled evidence requests human review; it is not silently treated as a pass.
- Only an explicit semantic `pass` recommendation proceeds to final MP4 rendering and the existing full-decode technical check.
- The replacement scene remains saved to the project board if the semantic gate blocks export, so the creator can inspect the finding.
- This is a sampled vision-model assessment, not proof of every frame or event. It runs only when `AUTO_STUDIO_VISUAL_REVIEW_ENABLED=true` and the separate `AI_VISION_MODEL` is configured. Vision-provider usage may incur charges; keep it disabled until the account owner approves configuration.


## Adaptive scene editing proposals

Auto Studio analyses measured scene durations alongside narration-density estimates and optional visual-review findings. It creates an advisory, scene-by-scene proposal with bounded hold suggestions, narration-shortening recommendations, review flags, rationale, and a recalculated crossfade timeline.

- A suggested final-frame hold is capped at 1.25 seconds per scene by default.
- The proposed total timeline is capped at 600 seconds; if a proposal would exceed that cap, the engine falls back to a narration-shortening recommendation.
- Visual-review flags take priority and require human review.
- The plan is saved in Auto Studio job details. It does not modify the rendered timeline or regenerate media; explicit approval and a later renderer integration are required before any proposed edit is applied.
- Timing and narration estimates are advisory. Word-level subtitle alignment and measured audio duration remain the stronger synchronization signals.


### Applying adaptive scene holds during Auto Studio rendering

The adaptive planner can now pass approved-by-owner, render-only final-frame holds into the FFmpeg renderer. Set `AUTO_STUDIO_ADAPTIVE_EDITS_ENABLED=true` in the API server environment to enable this behavior; it is off by default. The renderer pads only the selected scene's final frame before crossfading, then recalculates the timeline so scene starts and sound-effect offsets stay aligned. Scene-estimated subtitles and generated music duration use the updated timeline; measured narration duration can still extend the final visual tail if needed. Scenes flagged for visual review are never automatically held. This setting does not trigger any additional paid provider generation.


### Final synchronization report

After MP4 integrity and full-decode validation, Auto Studio measures the rendered MP4 duration and compares it with the recalculated scene timeline, measured narration duration, and final subtitle cue. It records scene start/end boundaries and flags duration mismatches or subtitle tails that fall outside reasonable coverage. Synchronization findings are advisory warnings in the quality report; they do not silently alter the finished render.


### Bounded automatic export repair

The final synchronization stage can automatically repair one narrow, deterministic issue: a subtitle tail that extends slightly beyond the rendered picture while a primary audio track exists and the subtitle tail remains within the measured narration duration. It extends the final frame by at most five seconds, rerenders from the already archived/generated scene clips and existing audio/subtitles, then repeats MP4 and synchronization validation. It does not call a media-generation provider, change scene content, or rewrite subtitle timing. Larger overhangs, captions beyond narration, missing audio, and other quality warnings remain manual-review items. The repair outcome and second-pass report are stored with the Auto Studio job.


### Durable Auto Studio worker queue

Auto Studio requests are persisted in the configured database and picked up by a lifespan-managed worker (when embedded-worker mode is enabled) or by separately deployed worker processes. Jobs track attempt count, worker ownership and a renewable lease. On startup, expired pre-generation jobs are safely requeued; jobs that may already have triggered paid media generation are marked interrupted for review rather than replayed and risking duplicate charges. Owners can cancel queued jobs immediately or request cooperative cancellation at the next safe production checkpoint. Job progress remains available through the existing owner-scoped job status endpoints.

SQLite supports separate API/worker processes on one host using the same database file and reliable SQLite locking. PostgreSQL uses row-level queue locking and supports multiple worker processes across hosts when they share the same configured database.


### Dedicated Auto Studio worker process

A separate worker entry point is available with `cd api && python -m app.worker`. For a split API/worker deployment, set `AUTO_STUDIO_EMBEDDED_WORKER=false` on the API and run one or more dedicated worker processes using the same `DATABASE_PATH`, media-storage configuration, and provider environment. Workers poll the durable queue, claim jobs transactionally, renew leases independently during long provider calls, and stop cleanly on SIGINT/SIGTERM. The API can continue serving project, asset, and job-status requests without executing the production workload.

**Storage boundary:** SQLite is intended for local development or API/worker processes on one host using the same database file on storage that supports SQLite locking. For workers across multiple hosts, configure PostgreSQL with the same `DATABASE_URL` on the API and every worker; PostgreSQL job claiming uses `FOR UPDATE SKIP LOCKED` to coordinate concurrent workers. Provider task recovery remains conservative: if a worker dies after media generation may have started, the job is marked interrupted rather than automatically replayed.


## PostgreSQL and distributed Auto Studio workers

SQLite remains the default for local development. To use PostgreSQL, install the API requirements and set `DATABASE_URL` on both the API and every worker process. When configured, PostgreSQL replaces SQLite for projects, assets, production boards, chat, YouTube snapshots/connections, and Auto Studio jobs.

The storage layer keeps the existing parameterized query API, translates SQLite-style placeholders, and uses PostgreSQL schema introspection. Auto Studio workers claim jobs with row-level `FOR UPDATE SKIP LOCKED` locking, so multiple workers can safely claim separate queued jobs. Each worker must use the same PostgreSQL database URL and the same private media-storage/provider configuration.

Example:

```env
DATABASE_URL=postgresql://studio:password@your-postgres-host:5432/ai_faceless_studio
AUTO_STUDIO_EMBEDDED_WORKER=false
```

Run the API normally and start one or more worker processes with `cd api && python -m app.worker`. Use a managed PostgreSQL service, TLS, restricted database roles, backups, and secret-manager environment injection for production. Do not commit real connection strings or passwords. Existing SQLite data is not automatically copied to PostgreSQL; use an explicit migration/export process before switching an existing installation.


### Production Operations Centre

The Auto Studio workspace includes an authenticated operations overview at
`GET /api/operations/overview`. It reports the signed-in owner's queue counts
(queued, running, completed, failed, cancelled, and interrupted), the oldest
queued-job age, and aggregate worker liveness based on heartbeats seen within
the previous 90 seconds. It does not expose other owners' job records.

Dedicated workers persist an idle/running/stopping heartbeat and refresh it
while long provider calls are in progress. The Auto Studio screen refreshes
the operations summary every 15 seconds. A worker is considered active only
when its last heartbeat is recent; stale worker records remain in the database
but are excluded from the live count. These are operational signals, not a
guarantee that a provider or render process is healthy.


The operations overview also exposes a derived queue state (`idle`, `queued`, `processing`, or `waiting_for_worker`) and a worker state (`online` or `offline`). The dashboard shows all six terminal and active queue categories, including cancelled and interrupted jobs. Worker counts are service-wide liveness aggregates only; owner-specific job counts remain scoped to the authenticated account.


### Operations alerts

The operations overview derives actionable alerts from owner-scoped queue state: queued work with no recent worker heartbeat, queue waits of at least five minutes, backlogs of five or more queued jobs, and running jobs with missing or expired worker leases. Critical alerts are surfaced separately from warnings in the Auto Studio dashboard and refresh with the 15-second operations poll. These are in-app signals only; email, SMS, pager, and third-party notification delivery are not configured. An expired lease is a review signal, not an automatic retry, to avoid duplicate provider charges.


### Auto Studio incident history and safe recovery guidance

When a worker lease expires, startup recovery writes an owner-scoped incident record. Jobs still in the pre-generation planning stage are returned to the queue and receive a `safe_to_resume` recommendation. Jobs that may have started provider generation are marked interrupted and receive `review_before_retry`; the incident advises checking provider task state and saved assets before any new run. Incident creation is idempotent per job and incident type.

The authenticated `GET /api/operations/incidents` endpoint lists the signed-in owner's latest incidents. Owners can mark an incident reviewed with `POST /api/operations/incidents/{incident_id}/review`. Review only updates the incident record; it does not restart a job, submit provider work, or spend credits. No automatic paid-generation retry is performed.


### Auto Studio production analytics

The authenticated `GET /api/operations/analytics` endpoint summarizes the signed-in owner's latest 100 Auto Studio jobs. It reports status counts, completed and failed jobs, failure rate among terminal jobs, average creation-to-last-update duration for terminal jobs with valid timestamps, and totals by visual style and output format. The Operations Centre displays these metrics alongside queue health and incident history. Analytics are descriptive operational measures only; they do not predict audience engagement or YouTube performance. Duration includes queue and processing time, not just provider render time.

### Evidence-led YouTube trend briefs

The authenticated `POST /api/youtube/trend-brief` endpoint combines a public
30-day YouTube search sample with per-video view counts, then ranks sampled
results by observed views per day rather than lifetime views alone. It returns
the sample and caveats so the ranking is not presented as a complete category
census or a prediction. The AI brief identifies evidenced subject angles and
uncertainties, then proposes five newly written concepts. It is instructed not
to copy source titles, scripts, thumbnails, or distinctive creator expression.
This remains discovery assistance; it does not guarantee reach or performance.


### Channel-aware Auto Studio feedback

When a user has connected a YouTube channel with read-only channel and Analytics
scopes, Auto Studio can include the owner's recent per-video average view
percentage, average view duration, watch-time context and channel title patterns
in the production-planning prompt. The feedback is owner-scoped and best-effort:
if Analytics is unavailable or the channel has no usable history, the original
creator brief and selected style still drive planning. The job records whether
channel feedback was used and the approximate sample counts. Metrics are
descriptive hypotheses, not causal explanations or predictions. Public-facing
scripts and titles must not reveal private channel analytics.


## Phase 9: YouTube Channel Intelligence and Auto Studio feedback loop

YouTube Intelligence combines owner-authorized channel history, per-video YouTube Analytics, and public trend discovery to create original production guidance.

- Read-only OAuth scopes are used for channel and Analytics access. The integration does not publish, edit, or delete channel videos.
- Per-video reports include views, watch time, average view duration, average view percentage, subscriber gains, and engagement counts where YouTube returns them.
- Public trend research ranks a limited search sample by observed views per day and labels the sample limitations; it is not a complete category census or a performance prediction.
- `POST /api/youtube/strategy` combines the connected channel's title/style history, available retention signals, and an optional public trend topic into a unified strategy with original concepts, hooks, title options, visual directions, and an Auto Studio-ready production brief.
- The YouTube Intelligence screen can send that strategy to Auto Studio for review. The user still chooses whether to start production.
- Auto Studio queued jobs also receive private channel feedback when usable history is available. The job details report whether the feedback was used and the sample counts.
- Private channel analytics are internal planning context only. Prompts explicitly prohibit exposing private metrics or private video-performance details in public-facing titles, hooks, scripts, and briefs.
- AI-generated recommendations distinguish observed signals from hypotheses; retention and views-per-day are descriptive, not causal proof or guaranteed outcomes.
- Google OAuth, YouTube Data API, Analytics access, and AI provider configuration must be provisioned by the account owner in server-side environment settings. No channel was connected or modified as part of this implementation.


## Phase 10 — Professional export quality

Auto Studio and manual exports now use a configurable FFmpeg encoder profile:

- `draft`: faster encoding and smaller working files.
- `balanced`: default quality/speed trade-off.
- `high`: slower encoding with a higher-quality H.264 target.
- Configure with `AUTO_STUDIO_RENDER_QUALITY=draft|balanced|high`.
- Existing integrity, full-decode, black-frame, freeze-frame and audio-level checks remain in place. These checks are advisory where creative intent may include fades or still shots; they do not replace a human review or semantic scene validation.
- The encoder profile cannot restore detail absent from source clips. Provider output resolution and source quality still matter.

## Phase 11 — Natural-language production refinement

The authenticated `POST /api/projects/{project_id}/refine` endpoint accepts an editing instruction and returns a structured production-board revision. It preserves scene count, scene order and existing asset links; validates durations and transition names; and previews changes without saving by default. Send `apply=true` to save the validated revision. The Production Pipeline includes a preview-first AI refinement panel. The UI submits the exact preview the user approved; the server revalidates it before saving, so the applied revision is not silently regenerated.

## Phase 12 — Pluggable video-provider infrastructure

Video Studio and Auto Studio route through `api/app/video_provider_router.py`.

- `VIDEO_PROVIDER=runway` selects the existing Runway Developer API adapter.
- `VIDEO_PROVIDER=gateway` selects the normalized gateway adapter.
- The gateway contract is `POST /videos/generations` with `model`, `prompt`, and `ratio`, returning `task_id` or `id`; and `GET /videos/tasks/{task_id}`, returning `status` and an optional `output_url`.
- Configure `VIDEO_GATEWAY_BASE_URL`, `VIDEO_GATEWAY_API_KEY`, and `VIDEO_GATEWAY_MODEL` on the API server. Remote gateway URLs must use HTTPS.
- Configure exact trusted output hosts in `VIDEO_GATEWAY_OUTPUT_HOSTS`. Redirects are disabled and output hosts are allowlisted before download.
- The gateway is a normalized integration point, not a direct built-in Kling/Higgsfield/Replicate adapter. A gateway service must implement the documented contract and wrap a provider whose own terms and billing have been reviewed. Runway remains the only direct vendor adapter currently included.

## Phase 13 — YouTube publishing preparation

The Production Pipeline can prepare a YouTube upload package from a privately archived final MP4, including a title, description, tags, privacy preference and optional thumbnail reference. `POST /api/youtube/publish-package` validates ownership and returns a signed download link and metadata package.

**Actual publishing is intentionally disabled.** The current Google OAuth connection requests read-only scopes. Enabling upload would require explicit channel-owner approval, a separate OAuth consent flow for YouTube upload scope, updated token storage/consent handling, and a deliberate publish confirmation. This release does not request write access, upload media, change thumbnails, or modify channel metadata. A package marked prepared is not a published video.

## Phase 14 — Mobile and accessibility polish

The responsive workspace adds mobile-safe-area spacing, single-column layouts on narrow screens, larger touch controls, focus-visible keyboard outlines, overflow handling for generated text, and reduced-motion support. These CSS changes improve responsive behavior but do not constitute device-by-device QA; test supported browsers and real phones before launch.

## Payment readiness and offline launch mode

See [PAYMENT_READINESS.md](./PAYMENT_READINESS.md) for the current offline payment policy and the checklist required before enabling paid PRO access. Paid activation is blocked by default with `STUDIO_PAYMENTS_ENABLED=false`; the manual admin activation endpoint is not a payment gateway and does not verify provider payments.

## Phase 15 — Production readiness

- `GET /health/live` reports whether the API process is responding.
- `GET /health/ready` checks database connectivity and core authentication configuration, and reports safe readiness metadata for optional AI, media-storage, video and audio services. It never returns credentials.
- The readiness endpoint returns HTTP 503 when the database or Supabase authentication configuration is unavailable. Optional media-generation services may remain disabled.
- Production launch still requires the deployment owner to configure Supabase, private object storage, a shared PostgreSQL database, worker processes, provider credentials, trusted output hosts, HTTPS, CORS origins, backups, monitoring and recovery procedures.
- CI tests and builds do not prove a live deployment. No production database, cloud bucket, worker fleet, provider billing account or YouTube channel was provisioned by this repository change.


## Production owner handoff

Use [PRODUCTION_OWNER_RUNBOOK.md](./PRODUCTION_OWNER_RUNBOOK.md) for the ordered host, domain, Supabase, private-storage, deployment, smoke-test, backup and rollback steps. The runbook keeps paid generation and payment activation disabled during initial deployment and distinguishes repository checks from real production evidence.


## Operations and recovery

- [Auto Studio Job Recovery Runbook](AUTO_STUDIO_RECOVERY_RUNBOOK.md) — evidence-first manual recovery guidance for queued jobs, expired leases, interrupted exports, and dependency outages.


## Release gate

Use [PRODUCTION_LAUNCH_CHECKLIST.md](./PRODUCTION_LAUNCH_CHECKLIST.md) as the evidence-based release gate. It separates passing repository CI from real infrastructure, account-owner approvals, end-to-end media generation, backup recovery and public deployment verification. See [DEPLOYMENT.md](./DEPLOYMENT.md) for deployment operations, including the read-only PostgreSQL backup integrity audit.
