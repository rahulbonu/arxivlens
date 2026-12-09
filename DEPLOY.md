# Deploying ArxivLens

Frontend on Vercel, backend as a Docker container. The whole deployment holds
no precious state except uploaded PDFs: the index is 45 MB of embeddings that
any machine rebuilds from arXiv in about a minute.

## What the backend needs

| | |
|---|---|
| RAM | **1 GB minimum.** Peak resident size is ~523 MB (torch + `all-MiniLM-L6-v2`), so a 512 MB instance is killed on the first query. |
| Disk | 45 MB for the index. Needed only if uploaded PDFs must survive a restart. |
| Build | Docker. Image is ~1.5 GB, mostly CPU-only torch. |
| Network | Outbound HTTPS, for arXiv and the LLM provider. |

## 1. Backend on Render (blueprint)

`render.yaml` in the repository root defines the service, so almost nothing is
configured by hand.

1. Push the repo to GitHub (done).
2. In Render: **New → Blueprint**, choose this repository, apply.
3. Render reads `render.yaml` and prompts for the two values deliberately kept
   out of git:
   - `GEMINI_API_KEY` — your key
   - `ALLOWED_ORIGINS` — the frontend's exact origin. If the frontend does not
     exist yet, put `http://localhost:3000` and change it later.
4. Confirm the plan has **at least 1 GB of RAM**. The blueprint asks for
   `standard`; Render renamed plans in August 2026 to IDs such as `1c-2g`, so
   this may need adjusting in the dashboard. **Do not accept a 512 MB plan** —
   the container needs ~480–520 MB resident and will be OOM-killed.
5. Deploy. **The first boot takes several minutes**: it builds the image
   (~2.6 GB, mostly torch) and then, because the disk starts empty and
   `SEED_ON_BOOT=1`, downloads ten papers and computes 8,301 embeddings before
   the server binds its port. Later restarts find the disk populated and start
   immediately.

If that first deploy times out waiting for the port, move the seeding to a
pre-deploy step instead — set `SEED_ON_BOOT=0` and add
`preDeployCommand: python seed_papers.py` to the service.

### Verify

```bash
curl https://YOUR-SERVICE.onrender.com/api/health
```

Expect `status: ok` with ten papers, 1,282 chunks and 8,301 sentences.
`status: degraded` means the process is alive but the index is empty.

## 1b. Backend on any other host

Create a Docker web service pointing at `backend/`, on an instance with at
least 1 GB of RAM.

Environment variables:

| variable | value | notes |
|---|---|---|
| `LLM_PROVIDER` | `gemini` or `anthropic` | |
| `GEMINI_API_KEY` | your key | set as a secret |
| `ANTHROPIC_API_KEY` | your key | only if using Anthropic |
| `ALLOWED_ORIGINS` | `https://your-app.vercel.app` | comma-separated; **without this the browser blocks every request** |
| `ALLOWED_ORIGIN_REGEX` | `https://.*\.vercel\.app` | optional, admits Vercel preview URLs |
| `SEED_ON_BOOT` | `1` | build the index at start-up if it is missing |
| `RETRIEVER` | `sentence_window` | optional, this is the default |

`PORT` is supplied by the platform; `start.sh` reads it. Do not hardcode 8000.

### Will the index survive a restart?

| | Persistent volume | `SEED_ON_BOOT=1` |
|---|---|---|
| Setup | mount a volume at `/app/chroma_db` | set one variable |
| Start-up | fast | +1–2 minutes on a cold index |
| The 10 seeded papers | persist | rebuilt every time |
| **PDFs a visitor uploads** | **persist** | **lost on restart** |
| Cost | ~45 MB of volume | free |

Use the volume if the upload feature is part of what you are demonstrating.
`SEED_ON_BOOT` is fine if the seeded corpus is the demo.

### Verify

```bash
curl https://YOUR-BACKEND/api/health
```

`status: ok` with `index.ready: true` and non-zero `papers`, `chunks` and
`sentences` means the service came up with its content. `status: degraded`
means the process is alive but the index is empty — see the table above.

## 2. Frontend

On Vercel: import the repo, set **Root Directory** to `frontend`, and add

```
NEXT_PUBLIC_API_URL=https://YOUR-BACKEND
```

with no trailing slash. Then deploy.

> `NEXT_PUBLIC_*` values are inlined into the bundle at **build** time, not
> read at runtime. Setting this variable after the first build changes
> nothing until you redeploy — the site keeps calling `http://localhost:8000`,
> which is the most common "it works locally" failure.

## 3. Close the loop

Set `ALLOWED_ORIGINS` on the backend to the real Vercel URL and restart it.
Open the site, ask a question, and confirm an answer with citations comes back.

## Local Docker

```bash
cd backend
docker build -t arxivlens-api .
docker run --rm -p 8000:8000 \
  -e PORT=8000 \
  -e LLM_PROVIDER=gemini -e GEMINI_API_KEY=... \
  -e ALLOWED_ORIGINS=http://localhost:3000 \
  -v "$(pwd)/chroma_db:/app/chroma_db" \
  arxivlens-api
```

The mount reuses the index you already built, so start-up is immediate.

## Failure modes

| Symptom | Cause |
|---|---|
| Container killed, restart loop | instance under 1 GB of RAM |
| Browser: "Failed to fetch" | `ALLOWED_ORIGINS` does not match the site's origin exactly |
| Frontend calls `localhost:8000` | env var set after the build — redeploy |
| `/api/health` degraded, 0 papers | ephemeral disk and `SEED_ON_BOOT` unset |
| First query takes ~10 s | cold start loading the model; expected |
| Build fails or is enormous | missing `.dockerignore`, or GPU torch instead of the CPU wheel |
| Port binding error | something other than `$PORT` was used |

## Costs

Frontend is free on Vercel. A 1 GB always-on backend runs roughly **$7–10 a
month** across Render, Fly.io and Railway; a small VPS is cheaper if you are
willing to manage TLS yourself. Check current prices before committing — they
move, and free tiers rarely offer the 1 GB this needs.
