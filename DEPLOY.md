# Deploying the Multi-Agent Finance Assistant

This is a stateless FastAPI service, so it deploys cleanly on any platform that
runs a web process. It needs **no GPU** and runs comfortably on free tiers. All
config is via environment variables (see `.env.example`); no key is strictly
required to boot (Yahoo/yfinance need none; the Q&A layer falls back to a
template without a Gemini key).

## Option A — Render (recommended, matches the included `render.yaml`)

1. Push this folder to its own GitHub repo.
2. In Render: **New + → Blueprint**, select the repo. Render reads `render.yaml`.
3. Add your secrets in the dashboard when prompted: `GEMINI_API_KEY`,
   `ALPHA_VANTAGE_API_KEY` (both optional).
4. Deploy. Render gives you `https://<name>.onrender.com`.

Health check is wired to `/health`. Note the free instance sleeps after
inactivity and cold-starts on the next request.

CLI alternative:
```bash
render blueprint launch     # from the repo root, with the Render CLI installed
```

## Option B — Docker (portable: Fly.io, Railway, Cloud Run, ECS, a VPS)

```bash
docker build -t finance-assistant .
docker run -p 8000:8000 \
  -e GEMINI_API_KEY=... \
  -e ALPHA_VANTAGE_API_KEY=... \
  finance-assistant
```

The container binds to `$PORT` (defaults to 8000), which is what Railway,
Fly.io, and Cloud Run inject automatically.

* **Fly.io:** `fly launch` (it detects the Dockerfile), then
  `fly secrets set GEMINI_API_KEY=... ALPHA_VANTAGE_API_KEY=...`, then `fly deploy`.
* **Railway:** New Project → Deploy from repo; it auto-detects the Dockerfile.
  Add the same vars under Variables.
* **Google Cloud Run:** `gcloud run deploy --source .` and set env vars in the
  console or with `--set-env-vars`.

## Option C — AWS (matches the Lambda/API Gateway experience on your resume)

For a serverless deploy, wrap the FastAPI app with **Mangum** and ship it as a
Lambda behind API Gateway:

```bash
pip install mangum
```
```python
# lambda_handler.py
from mangum import Mangum
from app.main import app
handler = Mangum(app)
```
Package with the dependencies (or a container image to ECR), point the Lambda
handler at `lambda_handler.handler`, and front it with an HTTP API Gateway.
For a long-running container instead, ECS Fargate using the same `Dockerfile`
is the simplest path.

## Post-deploy smoke test

```bash
curl https://<your-host>/health
curl https://<your-host>/quote/AAPL
curl -X POST https://<your-host>/query \
  -H 'content-type: application/json' \
  -d '{"message":"Forecast NVDA next week and explain the technicals"}'
```

## Production notes

* CORS is currently `*` — lock `allow_origins` in `app/main.py` to your frontend
  domain before going live.
* The in-process cache (`CACHE_TTL_S`) is per-instance; fine for a single dyno.
  If you scale horizontally and want shared caching, swap it for Redis.
* Add a rate limiter (e.g. slowapi) if exposing the endpoint publicly, since the
  upstream data providers themselves rate-limit.
