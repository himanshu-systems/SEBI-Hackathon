# 🚀 IPO Setu — Deployment Guide

## Architecture

```
┌────────────────────┐        HTTPS        ┌────────────────────┐
│     NETLIFY        │  ───────────────►   │     RAILWAY        │
│   (Frontend)       │    API calls via    │    (Backend)       │
│                    │  NEXT_PUBLIC_API_BASE│                    │
│  Next.js SSR/SSG   │                     │  FastAPI + uvicorn │
│  *.netlify.app     │                     │  *.up.railway.app  │
└────────────────────┘                     └────────────────────┘
```

---

## Step 1 — Deploy the Backend on Railway

### 1a. Push your code to GitHub

Make sure your repository is pushed to GitHub (Railway connects to it).

### 1b. Create a new Railway project

1. Go to https://railway.com and sign in
2. Click **"New Project"** → **"Deploy from GitHub Repo"**
3. Select your **SEBI** repository

### 1c. Configure the service

In the Railway service settings:

| Setting             | Value                                     |
|---------------------|-------------------------------------------|
| **Root Directory**  | `/`  (repo root — the Dockerfile copies schemas/) |
| **Dockerfile Path** | `ipo-setu/backend/Dockerfile`             |
| **Start Command**   | `python -m uvicorn api:app --host 0.0.0.0 --port $PORT` |

> **IMPORTANT:** Railway auto-injects `$PORT`. The start command above uses it. Do NOT hardcode 8000.

### 1d. Set environment variables

In **Settings → Variables**, add:

| Variable                  | Value                              |
|---------------------------|------------------------------------|
| `PORT`                    | *(auto-set by Railway — don't touch)* |
| `ALLOWED_ORIGINS`         | `https://YOUR-SITE.netlify.app`    |
| `GEMINI_API_KEY`          | *(your key, if using Gemini)*      |
| `ANTHROPIC_API_KEY`       | *(your key, if using Anthropic)*   |
| `OPENAI_API_KEY`          | *(your key, if using OpenAI)*      |
| `LLM_PROVIDER`           | *(leave empty for auto-detect)*    |

> **TIP:** If you don't set any API key, the app still works using the **deterministic mock** AI provider.

### 1e. Generate a public URL

1. Go to **Settings → Networking**
2. Click **"Generate Domain"** — you'll get something like `https://your-app-production.up.railway.app`
3. **Copy this URL** — you'll need it for the frontend

### 1f. Verify the backend

Open `https://your-app.up.railway.app/api/ai/status` in your browser. You should see:
```json
{"provider": "mock", "model": "deterministic-mock", "live": false}
```

---

## Step 2 — Deploy the Frontend on Netlify

### 2a. Create a new Netlify site

1. Go to https://app.netlify.com and sign in
2. Click **"Add new site"** → **"Import an existing project"**
3. Connect to your GitHub repo

### 2b. Configure build settings

| Setting               | Value                       |
|-----------------------|-----------------------------|
| **Base directory**    | `ipo-setu/frontend`         |
| **Build command**     | `npm ci && npm run build`   |
| **Publish directory** | `ipo-setu/frontend/.next`   |

### 2c. Install the Next.js plugin

In **Site settings → Build & deploy → Plugins**, install **`@netlify/plugin-nextjs`**.

> The `netlify.toml` in the frontend directory already declares this plugin. Netlify should auto-detect it.

### 2d. Set environment variables

In **Site settings → Environment variables**, add:

| Variable                | Value                                          |
|-------------------------|------------------------------------------------|
| `NEXT_PUBLIC_API_BASE`  | `https://your-app-production.up.railway.app`   |

> **CAUTION:** This value is **baked into the client bundle at build time**. Every time you change it, you must **re-deploy / trigger a new build** on Netlify.

### 2e. Deploy

Click **"Deploy site"**. Netlify will run `npm ci && npm run build` and publish your site.

Your site will be live at `https://YOUR-SITE.netlify.app`.

---

## Step 3 — Connect them together

After both are deployed:

1. **Copy your Netlify URL** (e.g. `https://ipo-setu.netlify.app`)
2. **Go to Railway → Variables** and set:
   ```
   ALLOWED_ORIGINS=https://ipo-setu.netlify.app
   ```
3. **Go to Netlify → Environment variables** and verify:
   ```
   NEXT_PUBLIC_API_BASE=https://your-app-production.up.railway.app
   ```
4. **Trigger a rebuild on Netlify** (so the new API base gets baked in)

---

## Quick Reference — Files Created/Modified

| File | Purpose |
|------|---------|
| `ipo-setu/frontend/netlify.toml` | Netlify build config + Next.js plugin + security headers |
| `ipo-setu/backend/railway.json` | Railway deployment config |
| `ipo-setu/backend/Procfile` | Railway process definition |
| `ipo-setu/backend/Dockerfile.railway` | Alternative Dockerfile for Railway (if needed) |
| `ipo-setu/backend/api.py` | **Modified** — CORS now accepts `*.netlify.app` + `ALLOWED_ORIGINS` env var |
| `ipo-setu/backend/ipo_setu/model.py` | **Modified** — `SCHEMA_PATH` now has fallback resolution for Railway |

---

## Troubleshooting

### CORS errors in the browser console
- Verify `ALLOWED_ORIGINS` on Railway includes your exact Netlify URL (with `https://`, no trailing slash)
- The regex already allows any `*.netlify.app` subdomain, so it should work out of the box

### "Schema not found" on Railway
- The Dockerfile copies `schemas/` from the repo root. If using `Dockerfile.railway`, ensure the build context includes the repo root, or set `SCHEMA_DIR=/app/schemas` in Railway variables.

### API calls fail / 502 from Railway
- Check Railway logs: **Deployments → View Logs**
- Verify the backend starts successfully on `$PORT`
- Check `requirements.txt` has all dependencies

### `NEXT_PUBLIC_API_BASE` not working
- Remember: this is a **build-time** variable. After changing it, you **must rebuild** on Netlify
- Clear the Netlify build cache if needed: **Deploys → Trigger deploy → Clear cache and deploy site**

---

## Local Development (unchanged)

Your existing `docker compose up --build` still works for local development. The changes above are backward-compatible.

```bash
# Local dev (same as before)
docker compose up --build
# Frontend: http://localhost:3471
# Backend:  http://localhost:8471/docs
```
