# Launcher Files — RAG Study Assistant (V2)

Cross-platform install + run scripts for the FastAPI + React build. Drop them in the repo root, alongside `main.py`.

## Files

| File | Platform | When to run |
|---|---|---|
| `setup.bat` | Windows | Once, on first install |
| `start_app.bat` | Windows | Every time you want to start the app |
| `setup.command` | Mac / Linux | Once, on first install |
| `start_app.command` | Mac / Linux | Every time you want to start the app |
| `DEPLOYMENT_GUIDE.md` | — | Reference for cloud backup deployment |
| `TROUBLESHOOTING.md` | — | Common failures and fixes |

## First-time setup

### Windows
1. Drop the four launcher files into your project folder
2. Double-click `setup.bat`
3. Wait 3–5 minutes while it creates a venv, installs dependencies, and pre-downloads the embedding model
4. When it says "Setup complete", you're done

### Mac / Linux
1. Drop the four launcher files into your project folder
2. Open Terminal in that folder and run **once** to make the scripts executable:
   ```bash
   chmod +x setup.command start_app.command
   ```
3. Double-click `setup.command` (or run `./setup.command` in Terminal)
4. Wait 3–5 minutes
5. When it says "Setup complete", you're done

> Setup also copies `.env.example` to `.env` so you have a starting template for your OpenAI key.

## Daily use

Both launchers start a local web server at **http://localhost:8000** and open Uvicorn. The browser does not open automatically — visit the URL manually.

### With LLM mode (recommended for defence)

**Option A — `.env` file (persistent):**
```
OPENAI_API_KEY=sk-your-key-here
OPENAI_MODEL=gpt-4o-mini
```
Then just double-click the launcher.

**Option B — env var before launch:**
- Windows: `set OPENAI_API_KEY=sk-...` then `start_app.bat`
- macOS: `export OPENAI_API_KEY=sk-...` then `./start_app.command`

**Option C — paste into the UI:** click `SWITCH` in the top right corner of the running app. The mode badge flips to green immediately. Held in memory only — gone after the next restart.

### Fallback mode (no API key)

Just launch — the app runs with the amber badge in fallback mode. Useful for offline demos.

## What the launchers do

1. Confirm `main.py` exists in the same folder
2. Confirm the `.venv/` exists (created by the setup script)
3. Activate the venv
4. Check FastAPI + uvicorn are installed
5. Detect whether `.env` exists and report LLM/fallback status
6. Launch `uvicorn main:app --host 0.0.0.0 --port 8000`
7. Pause on exit so any error stays readable

## What they intentionally don't do

- They don't recreate the venv every run (slow)
- They don't auto-update dependencies (risky during defence week)
- They don't manage your API key (security — you set it)
- They don't bundle Python — install it once via python.org
- They don't auto-open the browser (some kiosk modes refuse this)

## Defence-day pre-flight

The night before defence:
1. Cold-boot the laptop
2. Double-click `start_app.bat` (or `.command`)
3. Open http://localhost:8000 — confirm the charcoal/gold theme renders, the mode badge appears
4. Confirm green badge when the key is set, amber when unset
5. Drag a small test PDF onto the upload zone — confirm the four stat cards populate
6. Click each generation tab — confirm output + citations
7. Export to .docx, open in Word — confirm formatting holds
8. Disable wifi → reload page → confirm the app still loads (vendored React/Babel)

## Cloud backup

See `DEPLOYMENT_GUIDE.md` for setting up a backup public URL. This is your insurance if the laptop fails on stage.

## Troubleshooting

See `TROUBLESHOOTING.md`.
