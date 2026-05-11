# Cloud Deployment Guide — Streamlit Community Cloud

Free public URL for your RAG Study Assistant. Use as a backup if the defence laptop fails, or as a shareable link for your portfolio.

**Time required:** 20–30 minutes (first time).
**Cost:** Free for public repos.
**Result:** A URL like `https://charles-rag-assistant.streamlit.app` that anyone can visit.

---

## Before you start

You need:
- GitHub account (free)
- The project committed to a Git repo locally
- Your OpenAI API key handy
- 20 minutes of focused time

---

## Step 1 — Push the repo to GitHub (5 minutes)

If your repo isn't on GitHub yet:

```bash
cd /path/to/your/rag-project

# Make sure logs/ and .venv/ are in .gitignore
# Your existing .gitignore should already cover these — confirm:
cat .gitignore

# If the repo isn't already initialised as a git repo
git init
git add .
git commit -m "Track A defence-ready build"
```

Then create a new repo on GitHub:

1. Go to **github.com/new**
2. Repository name: `rag-study-assistant` (or anything you prefer)
3. Visibility: **Public** (free tier requires public repos)
4. Do NOT tick "Add a README" — you already have one
5. Click **Create repository**

Connect your local repo to GitHub (copy the exact commands GitHub shows you):

```bash
git remote add origin https://github.com/YOUR-USERNAME/rag-study-assistant.git
git branch -M main
git push -u origin main
```

If you've never authenticated GitHub from the command line: GitHub requires a personal access token, not your password. Generate one at **github.com/settings/tokens → Generate new token (classic) → tick `repo` scope**. Use it as the password when Git prompts.

---

## Step 2 — Sign up for Streamlit Community Cloud (2 minutes)

1. Go to **share.streamlit.io**
2. Click **Continue with GitHub** — log in with the same GitHub account
3. Authorize Streamlit to access your repos when prompted

---

## Step 3 — Deploy the app (5 minutes)

1. On the Streamlit Cloud dashboard, click **Create app** (top right)
2. Choose **Deploy a public app from GitHub**
3. Fill in the form:
   - **Repository:** `YOUR-USERNAME/rag-study-assistant`
   - **Branch:** `main` (or `master` if your repo uses that)
   - **Main file path:** `app.py`
   - **App URL:** Customise to something like `charles-rag-assistant` — this becomes the subdomain. Keep it professional, this URL goes on your portfolio.

4. Click **Advanced settings** (do not skip this):
   - **Python version:** Pick **3.12** — your pinned requirements were tested for 3.13 but 3.12 has the best wheel coverage on Streamlit Cloud. If 3.12 doesn't appear, pick the highest available.
   - **Secrets:** Paste this exactly (replacing the placeholder with your real key):
     ```toml
     OPENAI_API_KEY = "sk-your-actual-key-here"
     ```
     No quotes around the variable name. No brackets. No `[section]` header — the key must be at the top level so it becomes an environment variable that `os.environ["OPENAI_API_KEY"]` can read.

5. Click **Deploy**

Streamlit Cloud now clones your repo, installs `requirements.txt`, and starts the app. First deploy takes 3–8 minutes because `sentence-transformers` downloads the embedding model and `pymupdf` + `faiss-cpu` install their native binaries.

Watch the logs in the right-hand panel. Common failures and fixes are in the troubleshooting section below.

---

## Step 4 — Verify the deployed app (5 minutes)

Once you see "Your app is in the oven" → "Your app is live":

1. The browser auto-redirects to your app URL
2. **Confirm green LLM badge** in the top-right corner of the app (means the secret is wired correctly)
3. Upload one small PDF — confirm indexing completes
4. Run a Q&A query — confirm it generates an answer with citations
5. Open the **Project metrics** tab — confirm the query was logged

If the badge is amber instead of green, the secret was misconfigured. See troubleshooting.

---

## Step 5 — Save the URL (1 minute)

- Bookmark the URL on your defence laptop
- Save it to your phone as a fallback
- Send it to yourself via email so it's reachable from any device

The URL is permanent for as long as the repo exists and you don't manually delete the app from your Streamlit Cloud dashboard.

---

## Updating the deployed app

Any `git push` to the `main` branch automatically redeploys. No manual step needed. Useful if you spot a bug during dry runs.

```bash
git add .
git commit -m "fix: <what you fixed>"
git push
```

Streamlit Cloud detects the push within 30 seconds and starts rebuilding. Watch logs in the dashboard.

---

## Troubleshooting

### Build fails with "ERROR: Could not find a version that satisfies the requirement faiss-cpu==1.9.0"

Streamlit Cloud's Python 3.12 environment may not have wheels for this version. Options in order of preference:

1. Edit `requirements.txt`, change to `faiss-cpu==1.8.0`, commit, push
2. If 1.8.0 also fails, change to `faiss-cpu>=1.7.4`
3. If FAISS keeps failing, remove the line entirely — the code already falls back to numpy similarity. It works, just slower.

### Build fails with sentence-transformers timeout

The model download (~90MB) sometimes exceeds Streamlit Cloud's first-build timeout. Fix:

1. In the app, lazy-load the model — only download on first ingestion, not at app startup
2. Or use a smaller embedding model: change `all-MiniLM-L6-v2` default to `all-MiniLM-L6-v2` (already the smallest) or accept the timeout and just retry the build

### Green badge expected but amber shows

The secret didn't reach `os.environ`. Check:

1. In Streamlit Cloud dashboard, open the app → **Settings** → **Secrets**
2. Confirm the line reads exactly `OPENAI_API_KEY = "sk-..."` with no `[section]` above it
3. After saving, click **Reboot app** in the same settings page — secret changes need a reboot

### App is slow / runs out of memory

Streamlit Community Cloud free tier gives you **1GB RAM**. With sentence-transformers (~400MB) + FAISS index + uploaded files, this can be tight.

Mitigations:
- Don't index huge files in the demo — keep test PDFs under 5MB each
- Limit `top_k` to 5 (already the default)
- If memory errors persist, the cloud build is not suitable for the demo. Fall back to the local launcher on the defence machine.

### App sleeps after inactivity

Free tier sleeps apps after a period of inactivity. First visit after a sleep takes 30–60 seconds to wake. For defence day:

- Visit the URL 10 minutes before your defence slot to wake it
- Keep the tab open during defence — it won't sleep while the tab is active

### "This app has gone over its resource limits"

Restart from the dashboard. If recurring, your usage exceeds free tier. For a defence demo this should never happen — if it does, switch to the local launcher.

---

## Defence-day strategy with cloud backup

1. **Primary path:** Local launcher on your laptop (`start_app.bat` or `start_app.command`). This is what you demo from.
2. **Backup path:** Cloud URL on your phone or a second device.
3. **If laptop fails mid-demo:** Calmly say "Let me switch to the cloud-deployed version." Open the URL on the projector via a backup device. Demo continues. This actually impresses examiners — it shows you planned for failure.

Do not present the cloud URL as the primary demo unless your campus internet is reliably fast. Local is always smoother on stage.

---

## After defence — what changes for SLAI

The cloud-deployed Streamlit version becomes a real portfolio artefact. You can:

- Link it from your LinkedIn project section
- Add it to charleshomsuk.xyz under a "Projects" section
- Mention it in your SLAI outreach as a working AI/RAG product, not just an idea
- Use the public URL during Sarah Solarin outreach as proof you ship working systems

Track B (Next.js + FastAPI rebuild) replaces this later, but the Streamlit cloud version is the "version 0.1" that proves the concept publicly.
