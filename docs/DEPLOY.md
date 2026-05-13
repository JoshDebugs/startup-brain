# Deploy

The deployment target is the **trace replay UI** — a read-only FastAPI app
that renders curated JSONL traces baked into the image. No LLM key, no
database, no vector store in production.

## Hugging Face Spaces (free, no card)

Hugging Face Spaces is the recommended host: free tier, no payment method
required, native Docker support, and it's the platform reviewers expect
to see AI demos on.

### Steps

1. **Sign up** at [huggingface.co/join](https://huggingface.co/join). No
   credit card required.

2. **Create a Space:** [huggingface.co/new-space](https://huggingface.co/new-space)
   - Name: `startup-brain` (or whatever — appears in the URL)
   - License: pick one (`apache-2.0` is a safe default)
   - **SDK: Docker** ← critical
   - Hardware: CPU basic (free)
   - Visibility: Public

3. **Get the Space's git URL** from the page that loads. Looks like:
   `https://huggingface.co/spaces/<your-username>/startup-brain`

4. **Add the HF frontmatter to README.md.** Hugging Face requires a YAML
   block at the very top of README.md. Paste this above the existing
   `# Startup Brain` heading:

   ```yaml
   ---
   title: Startup Brain
   emoji: 🧠
   colorFrom: blue
   colorTo: purple
   sdk: docker
   app_port: 8000
   pinned: false
   ---
   ```

5. **Push the project to the Space.** From the project directory:

   ```bash
   # If you don't already have a git repo:
   git init && git add . && git commit -m "initial commit"

   # Add HF as a remote and push
   git remote add space https://huggingface.co/spaces/<your-username>/startup-brain
   git push space main

   # First push will prompt for credentials. Use a HF access token from
   # https://huggingface.co/settings/tokens (create one with "write" scope).
   # Use it as the password.
   ```

6. **Wait ~2-3 minutes** for HF to build the Docker image. The Space
   page shows live build logs. When green, your URL is live:
   `https://<your-username>-startup-brain.hf.space`

### Updating the deployed traces

Once you have OpenRouter credit and run a real audit:

```bash
python -m brain.cli audit
cp traces/<latest>.jsonl demo/traces/00-full-sonnet-run.jsonl
git add demo/traces && git commit -m "add canonical Sonnet 4.5 run"
git push space main
```

HF rebuilds and redeploys automatically.

## Alternatives (if HF doesn't work for some reason)

- **Render** — free web service tier still exists last I checked; spins
  down on idle (cold start ~30s).
- **Fly.io** — best performance and lowest cold-start, but now requires
  a credit card even for the free machine size. If you have $0 / mo to
  spend, skip.
- **PythonAnywhere** — free Python hosting, no card, but Docker not
  supported on the free tier. Would require a non-Docker entry point.

## What NOT to deploy

- The agent pipeline (`brain audit`) — it needs `OPENROUTER_API_KEY` and
  has no reason to run on a public URL. Always run it locally.
- The Chroma vector store (`.chroma/`) — rebuilt from synthetic data on
  each local `brain ingest`; not in the image.
- Actual `.env` — never; the `.dockerignore` keeps it out of the build.

## Verifying the build locally without Docker

The Dockerfile installs only the UI deps. To prove the runtime works
without building the image:

```bash
python -m venv /tmp/ui-test
/tmp/ui-test/bin/pip install fastapi uvicorn pydantic pydantic-settings python-dotenv
PYTHONPATH=src \
BRAIN_DEMO_MODE=1 \
BRAIN_TRACE_DIR=$(pwd)/demo/traces \
/tmp/ui-test/bin/uvicorn brain.ui.server:app --port 8000
# open http://localhost:8000
```

This is the exact dependency set the container ships with.
