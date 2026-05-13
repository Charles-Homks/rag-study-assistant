# Cloud Deployment Guide — V2 (FastAPI)

Free public URL for your RAG Study Assistant. Use as a backup if the defence laptop fails, or as a shareable link for your portfolio.

The V2 build is plain FastAPI; the deployment story is **whatever can run a Python web app and serve static files**. Two free-tier options below; Render is the smoother of the two for first-time use.

**Time required:** 20–30 minutes (first time).
**Cost:** Free for the build sizes this project requires.
**Result:** A URL like `https://rag-study-assistant.onrender.com` that anyone can visit.

> Streamlit Community Cloud no longer applies — that was the V1 build. The git tag `streamlit-v1-stable` still works there if you ever want to redeploy that older version.

---

## Before you start

You need:
- GitHub account (free), already used to push this repo
- Your OpenAI API key handy (or you accept fallback-mode demo)
- 20 minutes of focused time

The repo must already be pushed to GitHub. If you haven't done that yet, see Section "Step 1" below.

---

## Step 1 — Push the repo to GitHub (5 minutes, if not already done)

```bash
cd /path/to/your/rag-project
git status                      # should be clean
git remote -v                   # should show origin pointing at github
git push origin main            # if you've made commits since
```

If the repo isn't on GitHub yet, follow the V1 guide's GitHub-creation steps (they're identical) — go to **github.com/new**, create `rag-study-assistant` as a public repo, then:

```bash
git remote add origin https://github.com/YOUR-USERNAME/rag-study-assistant.git
git push -u origin main
```

---

## Option A — Render.com (recommended, simpler)

### A1. Sign up
1. Go to **render.com** → sign up with GitHub
2. Authorise Render to read your public repos

### A2. Create the web service
1. Dashboard → **New** → **Web Service**
2. Connect the `rag-study-assistant` repository
3. Fill in:
   - **Name:** `rag-study-assistant` (becomes the subdomain)
   - **Region:** closest to your defence location
   - **Branch:** `main`
   - **Runtime:** `Python 3`
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Instance type:** Free
4. Click **Advanced** and add environment variables:
   - `OPENAI_API_KEY` = your real key (mark as secret)
   - `OPENAI_MODEL` = `gpt-4o-mini`
   - `PYTHON_VERSION` = `3.12.7` (best wheel coverage for our pins)
5. Click **Create Web Service**

First build takes 3–8 minutes (PyTorch + sentence-transformers + FAISS are large). Watch the build log.

### A3. Verify
Once status is "Live":
1. Visit the assigned URL (shown in the dashboard)
2. Confirm **green LLM badge** in the top-right corner — proves the secret reached the container
3. Upload a small PDF → confirm indexing completes
4. Run a Q&A query → confirm answer with citations
5. Open `Project metrics` tab → confirm the query is logged

### A4. Free-tier caveats
- The instance **sleeps after 15 minutes** of inactivity. First request after sleep takes 30–60 seconds. Visit the URL 10 minutes before defence to wake it.
- **512 MB RAM** ceiling. Keep test PDFs small (< 5 MB each) and `top_k` ≤ 5.
- Cold builds re-download sentence-transformers each time. If builds time out, downgrade to a smaller embedding model or pre-bundle the cache in the repo (not recommended for a class project).

---

## Option B — Railway.app

Similar shape to Render. Differences:
- Build command and start command are inferred from a `Procfile` if you have one, otherwise from `railway.json`. The simplest setup is the same start command as Render.
- Free credit instead of always-free; usable for a defence-week deployment.

### Steps
1. **railway.app** → sign up with GitHub
2. **New Project** → **Deploy from GitHub repo** → select `rag-study-assistant`
3. Variables tab → add `OPENAI_API_KEY`, `OPENAI_MODEL`
4. Settings → **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. **Networking** → enable a public domain

Otherwise the verification flow is identical.

---

## Updating the deployed app

Any `git push` to `main` triggers a redeploy on both platforms. No manual step needed.

```bash
git add .
git commit -m "fix: <what you fixed>"
git push
```

Watch the build log in the platform dashboard.

---

## Troubleshooting

### Build fails with "ERROR: Could not find a version that satisfies the requirement faiss-cpu==..."
The platform's Python may not have wheels for the pinned version. Options:
1. Pin to a version with cp312 wheels (`faiss-cpu==1.9.0.post1` works on 3.12)
2. Set `PYTHON_VERSION=3.11` in the platform env
3. Or drop FAISS — the code already falls back to numpy similarity (slower, still correct)

### Build times out on sentence-transformers download
The model is ~90 MB. Options:
1. Use a smaller embedding model in `.env`: `DEFAULT_EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2` is already the smallest in the family
2. Increase the platform build timeout if the dashboard exposes it
3. Cache the model in the repo (don't do this casually — adds 90 MB to every clone)

### Green badge expected but amber shows
The `OPENAI_API_KEY` didn't reach `os.environ`. Check:
1. Platform dashboard → environment variables → confirm the value is set and not just queued
2. Trigger a manual redeploy after adding the variable
3. The mode badge updates on the next status fetch (page reload). It's not cached client-side

### App is slow / runs out of memory
Free-tier RAM is tight. Mitigations:
- Keep PDFs under 5 MB each in the demo
- Use `top_k=5` (the default)
- If memory failures persist, the platform is not suitable for the live demo — fall back to the laptop launcher

### App sleeps after inactivity
Free tier sleeps the instance. For defence day, visit the URL 10 minutes before your slot to wake it.

---

## Defence-day strategy with cloud backup

1. **Primary path:** Local launcher on your laptop (`start_app.bat` / `start_app.command`). This is what you demo from.
2. **Backup path:** The cloud URL on your phone or a second device.
3. **If the laptop fails mid-demo:** Calmly say *"Let me switch to the cloud-deployed version"*. Open the URL on the projector via a backup device. Demo continues. This actually impresses examiners — it shows you planned for failure.

Local is always smoother on stage than cloud. Don't make cloud the primary unless the campus internet is reliable.

---

## After defence

The cloud-deployed version becomes a portfolio artefact:
- Link from LinkedIn project section
- Add to your personal site under Projects
- Use the public URL during outreach as proof you ship working systems
