# Deployment

The production layout uses free tiers:

| Piece | Host | How it is deployed |
|---|---|---|
| Web UI (static SPA) | **Cloudflare Pages** | CD workflow builds `frontend/` and runs `wrangler pages deploy` |
| API (Docker) | **Render** web service | CD workflow pushes the image to GHCR and calls the Render deploy hook |
| Database | **Render PostgreSQL** | Created by the `render.yaml` Blueprint; migrated by the container on start |
| Cache | Redis (optional) | Any Redis URL in `REDIS_URL`; without it an in-memory cache is used |

Cloudflare Pages serves static files only, so the Python API runs on Render. The API image uses the ONNX
embedder (no PyTorch) to fit the 512 MB free instance.

## 1. Local: Docker Compose

```bash
cp .env.example .env        # set JWT_SECRET; optionally LLM_PROVIDER + a key
docker compose up --build   # API :8000, web :5173, PostgreSQL, Redis
```

Open <http://localhost:5173>. If `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` are set, that admin is
created on first start; otherwise register a teacher account from the UI.

## 2. API on Render

1. Push the repository to GitHub (already done if you are reading this there).
2. Render dashboard → **New → Blueprint** → select the repository. Render reads [`render.yaml`](../render.yaml)
   and creates the `short-answer-grader-api` web service (Docker) and the `short-answer-grader-db` PostgreSQL
   database. `JWT_SECRET` is generated, and `DATABASE_URL` is wired from the database. The app adds the
   `asyncpg` driver to Render's `postgresql://` URL automatically.
3. In the service's **Environment** tab set:
   * `CORS_ORIGINS`: a JSON list containing your Pages URL, e.g.
     `["https://short-answer-grader.pages.dev"]`
   * `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD`: the first admin account
   * optional LLM judge: `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` (or the OpenAI / Azure / Gemini
     equivalents; see `.env.example`)
4. Wait for the first deploy. Check `https://<service>.onrender.com/api/v1/health` and the interactive docs at
   `/docs`.
5. **Settings → Deploy Hook**: copy the URL. In GitHub → *Settings → Secrets and variables → Actions*, add it
   as the secret `RENDER_DEPLOY_HOOK_URL`. From then on every merge to `main` redeploys after the image builds.

Free Render services sleep after 15 minutes without traffic; the first request after that takes about a
minute while the container starts.

## 3. Web UI on Cloudflare Pages

1. Cloudflare dashboard → **Workers & Pages → Create → Pages → Direct Upload** → create a project named
   `short-answer-grader` (any name works; see the variable below). You can skip the upload: CD deploys it.
2. **My Profile → API Tokens → Create Token** → template *Edit Cloudflare Workers*, or a custom token with
   *Account → Cloudflare Pages → Edit*. Copy the token.
3. Copy your **Account ID** (Workers & Pages overview, right-hand side).
4. In GitHub → *Settings → Secrets and variables → Actions*:
   * secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`
   * variables: `API_URL` = `https://<service>.onrender.com` (the UI calls `${API_URL}/api/v1`), and
     `CLOUDFLARE_PAGES_PROJECT` if you used a different project name.
5. Re-run the **CD** workflow (Actions → CD → *Run workflow*) or merge to `main`. The site is at
   `https://<project>.pages.dev`; add that origin to the API's `CORS_ORIGINS`.

Client-side routes work on reload because `frontend/public/_redirects` sends unknown paths to `index.html`.

## 4. CI/CD summary

* **CI** (`.github/workflows/ci.yml`, every push and PR): ruff, black, mypy, pytest with coverage on Python
  3.11 and 3.12; frontend lint, type-check, tests and build; `pip-audit` and `npm audit`; Docker build with a
  health-check smoke test and a Trivy scan of both images.
* **CD** (`.github/workflows/cd.yml`, merges to `main`): image to `ghcr.io/<owner>/short-answer-grader`
  (`latest` and the short SHA), then the Render deploy hook and the Cloudflare Pages deploy. Each deploy step
  is skipped with a notice until its secrets exist, so a fork stays green.
* The `production` GitHub environment can be given required reviewers to gate deploys.

## 5. Operations

* **Migrations** run automatically on container start for PostgreSQL (`alembic upgrade head`). To create one
  after changing `grader/db/models.py`: `alembic revision --autogenerate -m "..."`.
* **Model artifacts** are trained inside the image at build time from the checksum-pinned dataset. To change
  the model, change the code and rebuild; the engine version in the cache key changes with it, so cached
  grades are not reused.
* **Logs** are JSON lines on stdout with a `request_id` that is also returned in the `X-Request-ID` header.
* **Health**: `GET /api/v1/health` reports the database, cache, embedder and LLM status; Docker and Render use
  it for health checks.
* **Scaling**: batch jobs run inside the API process, so run one worker per container. To scale out, move
  `run_job` to a Redis-backed worker (see [ARCHITECTURE.md](ARCHITECTURE.md#batch-jobs)).

## Admin console site

The same frontend build also serves a separate admin console. Build it with `VITE_APP_MODE=admin`
(plus the usual `VITE_API_URL`): the login page then accepts administrators only, hides the demo
accounts and disables registration. On Render this is a second static site
(`admin-short-answer-grader`) from the same repo and `frontend` root; add its URL to the API's
`CORS_ORIGINS`. Create the first admin with `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD`
on the API service.

## Cloudflare Turnstile (login and registration)

Create a Turnstile widget in the Cloudflare dashboard (Turnstile → Add widget) with the site
hostnames, then set:

| Service | Variable | Value |
|---|---|---|
| API | `TURNSTILE_SECRET_KEY` | the widget's secret key |
| Main and admin static sites | `VITE_TURNSTILE_SITE_KEY` | the widget's site key |

The API then rejects `POST /auth/token` and `POST /auth/register` (403 `captcha_failed`) unless the
`X-Turnstile-Token` header holds a token Cloudflare confirms. With neither variable set, nothing changes.

## Built-in image captcha

Set `CAPTCHA_ENABLED=true` on the API. The login and register pages then show a five-character
image from `GET /auth/captcha`; the answer goes back in `X-Captcha-Id` and `X-Captcha-Answer`.
Each image is single use and expires after five minutes. No third-party account is needed, and it
can run alongside Turnstile.
