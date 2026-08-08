# Getting Started — running IPO Setu

This guide takes you from a fresh machine to the app running in your browser. The whole
thing **runs offline with no API key** (a built-in mock stands in for the AI), so you can
try everything without signing up for anything.

There are two parts that run at the same time:

- **Backend** — a Python API that generates the documents, runs the validation checks and the AI audit.
- **Frontend** — a Next.js web app (the wizard you click through), which talks to the backend.

You can run it **either** with Docker (one command — see below) **or** manually (sections 1–5).

---

## Option A — Run with Docker (easiest)

If you have **Docker Desktop** (https://www.docker.com/products/docker-desktop/) installed and running:

```bash
git clone https://github.com/himanshu-systems/SEBI-Hackathon.git
cd SEBI-Hackathon
docker compose up --build
```

Wait for both images to build, then open **http://localhost:3471** (the API is at
http://localhost:8471/docs). Stop with `Ctrl+C`, or remove the containers with `docker compose down`.

- No API key needed — the AI runs on the built-in mock.
- To use a live model, set a key in your shell first (e.g. `export ANTHROPIC_API_KEY=sk-ant-...`),
  **uncomment** that provider's SDK in `ipo-setu/backend/requirements.txt`, then
  `docker compose up --build`.
- Frontend on a different host? Rebuild with the backend URL the browser should use:
  `NEXT_PUBLIC_API_BASE=http://<host>:8471 docker compose up --build`.

The rest of this guide (Option B) is the manual, no-Docker setup.

---

## Option B — Run manually

## 1. What you'll need

| Tool | Version | Required? | Check it's installed |
|---|---|---|---|
| **Python** | 3.10 or newer | ✅ Required | `python --version` |
| **Node.js** | 18.17 or newer | ✅ Required (includes `npm`) | `node --version` |
| **Git** | any recent | ✅ To clone the repo | `git --version` |
| **Microsoft Word** | — | ⬜ Optional | only for converting a generated `.docx` to `.pdf` |
| **An LLM API key** | — | ⬜ Optional | Anthropic / Gemini / OpenAI — the app works without one |

Where to get them:
- **Python** → https://www.python.org/downloads/ (on Windows, tick *"Add Python to PATH"* during install)
- **Node.js** → https://nodejs.org/ (the "LTS" build; `npm` comes with it)
- **Git** → https://git-scm.com/downloads

> **Disk / network:** the first `npm install` downloads ~200–300 MB of packages. After that it runs offline.

---

## 2. Get the code

```bash
git clone https://github.com/himanshu-systems/SEBI-Hackathon.git
cd SEBI-Hackathon
```

---

## 3. Start the backend (Terminal 1)

**Windows (PowerShell):**
```powershell
cd ipo-setu\backend
python -m venv .venv                 # optional but recommended: an isolated environment
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn api:app --port 8471
```

**macOS / Linux:**
```bash
cd ipo-setu/backend
python3 -m venv .venv                # optional but recommended
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn api:app --port 8471
```

You should see `Uvicorn running on http://127.0.0.1:8471`. Leave this terminal open.

> Use `127.0.0.1`, not `localhost`, when pointing anything at the API. On Windows
> `localhost` resolves to `::1` first and uvicorn binds IPv4, so each call waits for the
> IPv6 connect to fail before falling back — measured at 2041 ms against 1.2 ms.
Quick check — open http://localhost:8471/docs to see the interactive API.

---

## 4. Start the frontend (Terminal 2)

Open a **second** terminal (leave the backend running in the first).

```bash
cd ipo-setu/frontend
npm install                          # first time only (downloads packages)
npm run dev
```

When it prints `Ready`, open **http://localhost:3471** in your browser.

> If the backend is on a different port than 8000, point the frontend at it:
> `NEXT_PUBLIC_API_BASE=http://localhost:8471 npm run dev`

---

## 5. Use the app

Step 1 offers two paths:

- **"Load demo issuer (Meridian Precision Components)"** — a fully populated fictional issuer, best
  for seeing the finished output straight away.
- **"Start a new company"** — an empty issuer, which is the real promoter journey. Nothing is
  asserted about your company, every disclosure renders `[●]`, and the worklist tells you exactly
  what is still needed.

Then walk the eight steps:

1. **Issuer** — company & offer details, plus the SEBI 2025 disclosures panel
2. **Worklist** — everything still needed, grouped by *who holds it*: your Company Secretary, your
   CFO, your plant head, your auditor, your merchant banker. Each item is labelled **Fetch** (a
   document that already exists), **Enter** (details to key in) or **Write** (narrative only you can
   write) — and the Enter/Write ones are answerable in place
3. **Financials** — upload a financials PDF or paste text; the AI structures it
4. **Documents & evidence** — the register of every certificate, consent, agreement and source
   document the draft depends on. Rows marked *readable* can be uploaded and read directly, which
   fills the model and marks the evidence received in one action
5. **Diligence** — the RED / AMBER / GREEN dashboard, every check citing its regulation, including
   the `XD-*` rules for what BSE actually sends observations on
6. **AI Draft** — narrative with sourced numbers in green (click one to see its source); hit
   **⚠ Adversarial test** to watch the audit catch a planted fake number
7. **Generate** — download the Draft Abridged Prospectus and the full Draft Red Herring Prospectus
8. **Review** — the merchant-banker workspace: sign off chapters, tick the Schedule V checklist,
   certify

A guided **6-minute walkthrough** is in [`ipo-setu/DEMO.md`](ipo-setu/DEMO.md).

---

## 6. (Optional) Generate documents from the command line

With the backend dependencies installed (step 3), from `ipo-setu/backend`:

```bash
python generate.py            data/demo-meridian.json         # Draft Abridged Prospectus  -> out/*-DAP.docx
python generate_prospectus.py data/demo-meridian.json --ai    # Full DRHP (AI narrative)   -> out/*-DRHP.docx
python validate.py            data/demo-meridian.json          # Verdict + out/*-validation.html
```

The generated files land in `ipo-setu/backend/out/`.

---

## 7. (Optional) Turn on the real AI

By default the app uses a deterministic **mock** (labelled "mock" in the top-right badge), which
produces real prose and a real audit — great for the demo. To use a live model, set **any one** key
in the terminal **before** starting the backend, then restart it:

**Windows (PowerShell):**
```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."     # or GEMINI_API_KEY / OPENAI_API_KEY
```
**macOS / Linux:**
```bash
export ANTHROPIC_API_KEY="sk-ant-..."     # or GEMINI_API_KEY / OPENAI_API_KEY
```

Then install that provider's SDK (only the one you use):
```bash
pip install anthropic          # or: google-generativeai   or: openai
```

The badge will switch to the provider and model name. Keys are read from the environment only —
nothing is stored in the repo.

---

## 8. (Optional) Run the end-to-end browser test

From `ipo-setu/frontend`, with **both** servers running:
```bash
npm install -D playwright
npx playwright install chromium
node e2e.js                     # drives all 6 steps headless; screenshots in e2e-shots/
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| **"Is the backend running?"** error in the app | Start the backend (step 3). It must be running for the wizard to load data. |
| Wizard loads but **"Load demo" does nothing** | The backend is on a different port — start the frontend with `NEXT_PUBLIC_API_BASE=http://localhost:<port> npm run dev`. |
| `python` not found (Windows) | Reinstall Python with *"Add to PATH"* ticked, or use `py` instead of `python`. |
| Port **3471 or 8471 already in use** | Use another port: `npm run dev -- --port 3472`, or `uvicorn api:app --port 8472` (then set `NEXT_PUBLIC_API_BASE` to match). |
| **PDF download / conversion fails** | DOCX→PDF needs Microsoft Word installed (via `docx2pdf`). The `.docx` itself always works without Word. |
| Uploaded a **scanned PDF** and extraction is empty | Only PDFs with a real text layer are supported (no OCR). Paste the text instead. |
| `next build` output has no `server.js` | Next picks the workspace root from the nearest lockfile; a stray `package-lock.json` further up your home directory nests the standalone build under `.next/standalone/<path>/`. `turbopack.root` in `next.config.mjs` pins it — do not remove it. |

---

## What runs where

```
SEBI-Hackathon/
└── ipo-setu/
    ├── backend/     ← Terminal 1:  python -m uvicorn api:app --port 8471   (http://localhost:8471)
    └── frontend/    ← Terminal 2:  npm run dev                             (http://localhost:3471)
```

That's it — backend in one terminal, frontend in another, browser at `localhost:3471`.
