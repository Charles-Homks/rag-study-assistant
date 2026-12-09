.PHONY: install dev backend frontend test lint eval build

install:            ## Install backend and frontend dependencies
	cd backend && uv sync
	cd frontend && npm install

backend:            ## Run the API with auto-reload on :8000
	cd backend && uv run uvicorn app.main:create_app --factory --reload --port 8000

frontend:           ## Run the Vite dev server on :5173 (proxies /api to :8000)
	cd frontend && npm run dev

dev:                ## Run both (needs two terminals on Windows: make backend / make frontend)
	$(MAKE) -j2 backend frontend

test:               ## Run all tests
	cd backend && uv run pytest -q
	cd frontend && npx vitest run

lint:               ## Lint and type-check everything
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app
	cd frontend && npx tsc -b && npx oxlint src

eval:               ## Download the corpus and run the retrieval evaluation
	uv run --project backend python eval/fetch_corpus.py
	uv run --project backend python eval/run_eval.py

build:              ## Build the front end so the API serves it at :8000
	cd frontend && npm run build
