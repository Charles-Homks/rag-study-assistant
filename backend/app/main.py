"""FastAPI application: JSON API under /api, plus the built front end at /."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool

from app import __version__
from app.api.schemas import (
    AskIn,
    ChatIn,
    ExamIn,
    ExportIn,
    KeyPointsIn,
    LLMSettingsIn,
    ScopeIn,
    SearchIn,
    WorkspaceIn,
)
from app.core.config import Settings, get_settings
from app.core.container import Container, build_container
from app.core.errors import AppError, NotFound
from app.export import exporters
from app.generation import service as gen
from app.ingest import service as ingest
from app.ingest.extract import SUPPORTED
from app.llm.providers import LLM, PROVIDERS, NoLLM, build_llm

log = logging.getLogger("studyassist")


def create_app(settings: Settings | None = None, llm: LLM | None = None) -> FastAPI:
    settings = settings or get_settings()
    c: Container = build_container(settings, llm)
    app = FastAPI(
        title="RAG Study Assistant",
        version=__version__,
        description="Grounded, cited study help over your own course materials.",
    )
    app.state.container = c
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            {"detail": exc.message, "kind": type(exc).__name__}, status_code=exc.status_code
        )

    def workspace_or_404(ws_id: str) -> None:
        if c.db.get_workspace(ws_id) is None:
            raise NotFound("Workspace not found.")

    # ---------------------------------------------------------------- status
    @app.get("/api/status")
    def status() -> dict[str, Any]:
        return {
            "version": __version__,
            "llm": {
                "provider": c.llm.name,
                "model": c.llm.model,
                "configured": not isinstance(c.llm, NoLLM),
            },
            "providers": {
                k: {"default_model": v.default_model, "needs_key": v.needs_key}
                for k, v in PROVIDERS.items()
            },
            "embedding_model": (
                settings.embedding_model if settings.embedding_backend == "fastembed" else "hashing"
            ),
            "reranker": settings.reranker_model if c.reranker else None,
            "supported_types": sorted(set(SUPPORTED)),
        }

    @app.post("/api/settings/llm")
    def set_llm(body: LLMSettingsIn) -> dict[str, Any]:
        """Switch model provider for this server process. Keys are held in memory only."""
        new = settings.model_copy(
            update={
                "llm_provider": body.provider,
                "llm_model": body.model or None,
                "llm_api_key": (body.api_key or "").strip() or None,
                "llm_base_url": body.base_url or None,
            }
        )
        c.set_llm(build_llm(new))
        return status()

    @app.post("/api/settings/llm/test")
    def test_llm() -> dict[str, Any]:
        reply = c.llm.complete(
            [{"role": "user", "content": "Reply with the single word: ok"}], max_tokens=5
        )
        return {"ok": True, "reply": reply.strip()}

    # ------------------------------------------------------------ workspaces
    @app.get("/api/workspaces")
    def list_workspaces() -> list[dict[str, Any]]:
        return [w.model_dump() for w in c.db.list_workspaces()]

    @app.post("/api/workspaces", status_code=201)
    def create_workspace(body: WorkspaceIn) -> dict[str, Any]:
        return c.db.create_workspace(body.name.strip(), body.description.strip()).model_dump()

    @app.get("/api/workspaces/{ws_id}")
    def get_workspace(ws_id: str) -> dict[str, Any]:
        ws = c.db.get_workspace(ws_id)
        if ws is None:
            raise NotFound("Workspace not found.")
        return ws.model_dump()

    @app.delete("/api/workspaces/{ws_id}", status_code=204)
    def delete_workspace(ws_id: str) -> Response:
        for d in c.db.list_documents(ws_id):
            ingest.delete_document(c, d.id)
        c.db.delete_workspace(ws_id)
        c.vectors.drop(ws_id)
        return Response(status_code=204)

    # ------------------------------------------------------------- documents
    @app.get("/api/workspaces/{ws_id}/documents")
    def list_documents(ws_id: str) -> list[dict[str, Any]]:
        workspace_or_404(ws_id)
        return [d.model_dump(exclude={"stored_path"}) for d in c.db.list_documents(ws_id)]

    @app.post("/api/workspaces/{ws_id}/documents")
    async def upload(
        ws_id: str, files: list[UploadFile] = File(...), ocr: bool = Form(False)
    ) -> dict[str, Any]:
        workspace_or_404(ws_id)
        added, errors = [], []
        for f in files:
            content = await f.read()
            try:
                doc = await run_in_threadpool(
                    ingest.ingest_file, c, ws_id, f.filename or "upload", content, ocr=ocr
                )
                added.append(doc.model_dump(exclude={"stored_path"}))
            except AppError as exc:
                errors.append({"file_name": f.filename, "error": exc.message})
            except Exception as exc:  # a corrupt file should not fail the whole batch
                log.exception("ingest failed")
                errors.append(
                    {
                        "file_name": f.filename,
                        "error": f"Could not read this file ({type(exc).__name__}).",
                    }
                )
        return {"added": added, "errors": errors}

    @app.delete("/api/documents/{doc_id}", status_code=204)
    def delete_document(doc_id: str) -> Response:
        ingest.delete_document(c, doc_id)
        return Response(status_code=204)

    @app.get("/api/documents/{doc_id}/file")
    def document_file(doc_id: str) -> FileResponse:
        doc = c.db.get_document(doc_id)
        if doc is None or not Path(doc.stored_path).exists():
            raise NotFound("Document not found.")
        media = "application/pdf" if doc.file_type == "pdf" else "application/octet-stream"
        return FileResponse(
            doc.stored_path,
            media_type=media,
            filename=doc.file_name,
            content_disposition_type="inline",
        )

    # ---------------------------------------------------------------- search
    @app.post("/api/workspaces/{ws_id}/search")
    def search(ws_id: str, body: SearchIn) -> list[dict[str, Any]]:
        workspace_or_404(ws_id)
        return gen.search_only(c, gen.Scope(ws_id, body.document_ids), body.query, body.k)

    # ------------------------------------------------------------------ chat
    @app.get("/api/workspaces/{ws_id}/chats")
    def list_chats(ws_id: str) -> list[dict[str, Any]]:
        return c.db.list_chats(ws_id)

    @app.post("/api/workspaces/{ws_id}/chats", status_code=201)
    def create_chat(ws_id: str, body: ChatIn) -> dict[str, Any]:
        workspace_or_404(ws_id)
        return {"id": c.db.create_chat(ws_id, body.title), "title": body.title}

    @app.get("/api/chats/{chat_id}/messages")
    def chat_messages(chat_id: str) -> list[dict[str, Any]]:
        return c.db.chat_messages(chat_id)

    @app.delete("/api/chats/{chat_id}", status_code=204)
    def delete_chat(chat_id: str) -> Response:
        c.db.delete_chat(chat_id)
        return Response(status_code=204)

    @app.post("/api/chats/{chat_id}/ask")
    async def ask(chat_id: str, body: AskIn) -> EventSourceResponse:
        ws_id = c.db.chat_workspace(chat_id)
        if ws_id is None:
            raise NotFound("Chat not found.")
        history = [
            {"role": m["role"], "content": m["content"]} for m in c.db.chat_messages(chat_id)
        ]
        c.db.add_message(chat_id, "user", body.question)
        if not history:
            with c.db.tx() as conn:
                conn.execute(
                    "UPDATE chats SET title = ? WHERE id = ?", (body.question[:80], chat_id)
                )

        def events() -> Any:
            for ev in gen.answer_stream(
                c, gen.Scope(ws_id, body.document_ids), body.question, history
            ):
                if ev["type"] == "done":
                    ev["message_id"] = c.db.add_message(
                        chat_id, "assistant", ev["answer"], ev["citations"]
                    )
                yield {"event": ev["type"], "data": json.dumps(ev)}

        async def stream() -> AsyncIterator[dict[str, str]]:
            async for item in iterate_in_threadpool(events()):
                yield item

        return EventSourceResponse(stream())

    # ----------------------------------------------------------------- study
    @app.post("/api/workspaces/{ws_id}/summary")
    def summary(ws_id: str, body: ScopeIn) -> dict[str, Any]:
        workspace_or_404(ws_id)
        return gen.summary(c, gen.Scope(ws_id, body.document_ids), body.refresh)

    @app.post("/api/workspaces/{ws_id}/key-points")
    def key_points(ws_id: str, body: KeyPointsIn) -> dict[str, Any]:
        workspace_or_404(ws_id)
        return gen.key_points(c, gen.Scope(ws_id, body.document_ids), body.n, body.refresh)

    @app.post("/api/workspaces/{ws_id}/exam-pack")
    def exam_pack(ws_id: str, body: ExamIn) -> dict[str, Any]:
        workspace_or_404(ws_id)
        return gen.exam_pack(c, gen.Scope(ws_id, body.document_ids), body.n, body.refresh)

    @app.post("/api/workspaces/{ws_id}/export")
    def export(ws_id: str, body: ExportIn) -> Response:
        ws = c.db.get_workspace(ws_id)
        if ws is None:
            raise NotFound("Workspace not found.")
        scope = gen.Scope(ws_id, body.document_ids)
        if body.kind == "summary":
            data, title = gen.summary(c, scope), f"{ws.name}: study summary"
        elif body.kind == "key_points":
            data, title = gen.key_points(c, scope, body.n or 10), f"{ws.name}: key points"
        else:
            data, title = gen.exam_pack(c, scope, body.n or 5), f"{ws.name}: exam pack"
        stem = f"{ws.name}-{body.kind}".replace(" ", "_")
        if body.format == "anki":
            if body.kind != "exam_pack":
                raise AppError("Anki export is available for exam packs only.")
            return Response(
                exporters.exam_to_anki_csv(data),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{stem}.csv"'},
            )
        md = exporters.to_markdown(body.kind, data, title)
        if body.format == "md":
            return Response(
                md,
                media_type="text/markdown",
                headers={"Content-Disposition": f'attachment; filename="{stem}.md"'},
            )
        return Response(
            exporters.to_docx(md),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{stem}.docx"'},
        )

    # ------------------------------------------------------------- front end
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            target = dist / path
            if path and target.is_file() and dist in target.resolve().parents:
                return FileResponse(target)
            return FileResponse(dist / "index.html")

    return app
