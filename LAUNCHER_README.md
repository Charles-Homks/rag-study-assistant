# Launcher Files — RAG Study Assistant

Four files in this drop, plus a deployment guide. Drop the launchers in the root of your repo (same folder as `app.py`).

## Files

| File | Platform | When to run |
|---|---|---|
| `setup.bat` | Windows | Once, on first install |
| `start_app.bat` | Windows | Every time you want to start the app |
| `setup.command` | Mac / Linux | Once, on first install |
| `start_app.command` | Mac / Linux | Every time you want to start the app |
| `DEPLOYMENT_GUIDE.md` | — | Reference for cloud backup deployment |

## First-time setup

### Windows
1. Drop the four launcher files into your project folder
2. Double-click `setup.bat`
3. Wait 3–5 minutes while it creates a venv and installs dependencies
4. When it says "Setup complete", you're done

### Mac / Linux
1. Drop the four launcher files into your project folder
2. Open Terminal in that folder and run **once** to make them executable:
   ```bash
   chmod +x setup.command start_app.command
   ```
3. Double-click `setup.command` (or run `./setup.command` in Terminal)
4. Wait 3–5 minutes
5. When it says "Setup complete", you're done

## Daily use

### With LLM mode (recommended for defence)

**Windows:**
```cmd
set OPENAI_API_KEY=sk-your-key-here
start_app.bat
```
Or set the env var permanently in System Properties → Environment Variables, then just double-click `start_app.bat`.

**Mac / Linux:**
```bash
export OPENAI_API_KEY=sk-your-key-here
./start_app.command
```
Or add the export line to your `~/.zshrc` or `~/.bashrc` to set it permanently.

### Fallback mode (no API key)

Just double-click the launcher. The app runs in fallback mode with the amber badge. Useful for demos when you want to show the system works without external dependencies.

## What the launchers do

1. Confirm `app.py` exists in the same folder
2. Confirm the `.venv/` exists (created by the setup script)
3. Activate the venv
4. Check Streamlit is installed
5. Report LLM mode status based on `OPENAI_API_KEY`
6. Launch Streamlit — browser opens automatically
7. Pause on exit so any error message stays readable

## What they intentionally don't do

- They don't recreate the venv every run (slow)
- They don't auto-update dependencies (risky during defence week)
- They don't manage your API key (security — set it yourself)
- They don't bundle Python — install it once via python.org

## Defence-day pre-flight

The night before defence:
1. Test `start_app.bat` (or `.command`) double-click — confirm browser opens, app loads, charcoal/gold theme renders
2. Test with API key set — confirm green badge
3. Test with API key unset — confirm amber badge
4. Close the app, restart the laptop, double-click the launcher again — confirm it still works after a cold boot

## Cloud backup

See `DEPLOYMENT_GUIDE.md` for setting up the Streamlit Community Cloud version. This is your insurance if the laptop fails on stage.

## Troubleshooting

### "Python is not installed or not on PATH"
Install Python 3.11 or 3.12 from python.org. On Windows, tick "Add Python to PATH" during installation.

### "Virtual environment not found at .venv\\"
You haven't run setup yet. Run `setup.bat` (Windows) or `setup.command` (Mac/Linux) first.

### Setup fails on `faiss-cpu`
Edit `requirements.txt`, change `faiss-cpu==1.9.0` to `faiss-cpu==1.8.0`, run setup again.

### App opens but shows amber badge despite API key being set
The launcher inherits environment variables from the shell that started it. If you set the API key in one terminal then double-clicked the launcher from a file manager, the file manager doesn't see the variable. Either:
- Set the env var permanently (System Properties on Windows, `~/.zshrc` on Mac)
- Launch from a terminal where the env var is already set

### "App has stopped" appears immediately
Streamlit crashed on startup. Read the lines above "App has stopped" in the terminal window for the actual error.
