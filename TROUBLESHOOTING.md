# Troubleshooting — RAG Study Assistant (V2)

Common failures during install, run, and demo. Each item has a check, the likely cause, and a fix.

## Install / setup

### "Python is not installed or not on PATH"
**Check:** open a terminal and run `python --version`.
**Cause:** Python isn't installed, or wasn't added to PATH during install (Windows).
**Fix:** Install Python 3.11 or 3.12 from python.org. On Windows, tick *"Add Python to PATH"* during installation.

### Setup fails on `faiss-cpu`
**Check:** the failing line in the setup output mentions `faiss-cpu`.
**Cause:** No prebuilt wheel for your Python version.
**Fix:** Edit `requirements.txt` to `faiss-cpu==1.9.0` (drop the `.post1`) or `faiss-cpu>=1.7.4`, then re-run setup. If that still fails, remove the line — the code falls back to numpy cosine similarity (slower, still correct).

### Setup hangs at sentence-transformers
**Check:** the last log line mentions `Downloading model`.
**Cause:** Slow network or a flaky Hugging Face mirror.
**Fix:** Cancel, re-run `setup.bat` (it picks up where it left off). The model is ~90 MB.

### `git clone` complains about case-insensitive filesystem
**Check:** on Windows you might see duplicate file warnings.
**Cause:** The repo has no name collisions, but Windows is case-insensitive by default. Safe to ignore.

---

## Run / launch

### "Virtual environment not found at .venv\\"
**Cause:** You haven't run setup yet.
**Fix:** Run `setup.bat` (Windows) or `setup.command` (Mac/Linux) once before launching.

### "main.py not found in this folder"
**Cause:** You're running the launcher from the wrong folder.
**Fix:** Place `start_app.{bat,command}` in the same folder as `main.py` and re-run.

### Server starts but nothing renders in the browser
**Check:** the terminal shows `Uvicorn running on http://0.0.0.0:8000`.
**Cause:** Browser isn't pointing at the right URL, or a previous server still has port 8000.
**Fix:** Visit **http://localhost:8000** explicitly. If you see "address in use", stop the older instance or change the port: `uvicorn main:app --port 8001`.

### Page loads but the React app stays blank
**Check:** open the browser devtools console (F12).
**Cause:** Vendored React/Babel scripts not loaded — typically wrong file paths.
**Fix:** Confirm `static/vendor/{react,react-dom,babel}.js` exist. If a fresh clone is missing them, re-run setup or `curl` them down manually:
```bash
curl -L https://unpkg.com/react@18.3.1/umd/react.development.js -o static/vendor/react.js
curl -L https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js -o static/vendor/react-dom.js
curl -L https://unpkg.com/@babel/standalone@7.29.0/babel.min.js -o static/vendor/babel.js
```

---

## LLM mode / OpenAI

### App opens but badge is amber when you expect green
**Cause:** `OPENAI_API_KEY` is not reaching the process.
**Fix:**
1. Confirm `.env` exists and contains a real key, OR
2. Paste the key into the Settings dialog (top-right `SWITCH` button), OR
3. If you set `OPENAI_API_KEY` in a different terminal session, restart the launcher

### Query returns fallback output even though badge is green
**Check:** open `logs/llm_errors.jsonl` — the last entry has the real error.
**Common causes:**
- `AuthenticationError: 401` → key is wrong or revoked
- `RateLimitError` → quota exhausted on the OpenAI account
- `Connection error` → no internet
- `model_not_found` → the configured model name is wrong; default is `gpt-4o-mini`

### Settings dialog "saves" but mode doesn't flip
**Cause:** The page didn't refresh status after save.
**Fix:** Reload the browser tab. The badge reads from `/api/status` on load. (V2 also refreshes after every generation, so making a query also refreshes the badge.)

---

## Indexing / generation

### Uploaded file is rejected with "Unsupported file type"
**Cause:** Extension not in the allow-list.
**Fix:** Use PDF, DOCX, PPTX, CSV, XLSX, TXT, or MD.

### Indexing times out
**Cause:** Very large file (hundreds of pages) on first run while the embedding model is still being downloaded.
**Fix:** Index a small file first to warm the model cache, then add the bigger file.

### Citations look wrong / locations are off
**Cause:** Chunk size and source-type mismatch (e.g. a 600-page PDF with a 220-word chunk size produces many chunks per page).
**Fix:** Open the sidebar, lower `chunk_size`, raise `chunk_overlap`, click Apply. The current index is invalidated; re-upload.

### "No matching evidence in the selected sources"
**Cause:** Both filters together exclude every chunk.
**Fix:** Set "Source file" to *All files* or "Source type" to *All types*.

---

## Export

### .docx download starts but Word reports the file is corrupt
**Check:** the bytes received should start with `PK` (zip magic).
**Cause:** The endpoint returned an error page instead of the file.
**Fix:** Look at the network response in devtools. Common reason: you tried to export before generating anything in the tab.

---

## Defence-day

### Laptop won't show the projector
This isn't an app problem. The system tray usually has a display option — *Duplicate* or *Extend*. The cloud URL (`DEPLOYMENT_GUIDE.md`) is your insurance.

### Wifi at the venue is unreliable
- The app runs fine offline as long as you've already run setup (the React/Babel are vendored).
- LLM mode requires internet — if the network drops, the badge flips to amber and you continue in fallback mode mid-demo. That's a feature, not a failure.

### Everything is broken and you have five minutes
Roll back to the Streamlit V1 build:
```bash
git stash
git checkout streamlit-v1-stable
.\setup.bat   # or ./setup.command
.\start_app.bat
```
Then demo at http://localhost:8501 instead.
