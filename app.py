"""ProofCall AI entrypoint: one-time setup, then serve API + React UI."""

import logging
import os

import uvicorn

from src.agents.transcription import _get_whisper_model
from src.api.server import build_app
from src.database.connection import get_engine, init_db
from src.graph.workflow import compile_workflow
from src.security.audit_logger import AuditLogger
from src.services import pipeline
from src.utils.config import load_config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("proofcall")


def main() -> None:
    config = load_config()
    engine = get_engine(config.db_path)
    init_db(engine)
    logger.info("Loading Whisper model: %s", config.whisper_model_size)
    _get_whisper_model()
    workflow = compile_workflow(config=config, db_engine=engine)
    pipeline.configure(workflow, AuditLogger(engine))
    app = build_app()
    # 0.0.0.0 for HuggingFace Spaces / containers, loopback for local dev.
    host = "0.0.0.0" if os.getenv("SPACE_ID") or os.getenv("PROOFCALL_DOCKER") else "127.0.0.1"
    uvicorn.run(app, host=host, port=int(os.getenv("PORT", "7860")))


if __name__ == "__main__":
    main()
