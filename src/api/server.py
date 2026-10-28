"""FastAPI backend for the React UI; also serves the built frontend if present."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.database.connection import init_db
from src.services import observability, pipeline

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
MEDIA_TYPES = {"pdf": "application/pdf", "json": "application/json"}


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    init_db()  # idempotent; also covers `uvicorn src.api.server:app`
    yield


def build_app() -> FastAPI:
    app = FastAPI(title="ProofCall AI API", lifespan=_lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(","),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/api/analyze")
    def analyze(
        audio: UploadFile = File(...),
        caller_id: str | None = Form(None),
        department: str | None = Form(None),
    ) -> dict:
        data = audio.file.read(MAX_UPLOAD_BYTES + 1)
        if not data:
            raise HTTPException(400, "The uploaded audio file is empty.")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Audio file is too large (50 MB max).")

        result = pipeline.process_call(
            data, os.path.basename(audio.filename or "recording"), caller_id, department
        )
        return {
            "status": result.status,
            "call_id": result.call_id,
            "error": result.error,
            "human_review": result.human_review,
            "review_reasons": result.review_reasons,
            "transcript": result.transcript,
            "summary_md": result.summary_md,
            "qa_md": result.qa_md,
            "pdf_url": f"/api/calls/{result.call_id}/report.pdf" if result.pdf_path else None,
            "json_url": f"/api/calls/{result.call_id}/report.json" if result.json_path else None,
        }

    @app.get("/api/calls/{call_id}/report.{kind}")
    def download(call_id: str, kind: str) -> FileResponse:
        if kind not in MEDIA_TYPES:
            raise HTTPException(404, "Unknown report type.")
        path = pipeline.get_download_path(call_id, kind)
        if path is None:
            raise HTTPException(404, "Report not found.")
        return FileResponse(
            path, media_type=MEDIA_TYPES[kind], filename=f"report-{call_id}.{kind}"
        )

    @app.get("/api/observability")
    def dashboard() -> dict:
        metrics_md, langsmith_md, rows = observability.get_observability_dashboard()
        return {
            "metrics_md": metrics_md,
            "langsmith_md": langsmith_md,
            "columns": observability.AUDIT_COLUMNS,
            "audit_rows": rows,
        }

    if FRONTEND_DIST.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
    return app


app = build_app()
