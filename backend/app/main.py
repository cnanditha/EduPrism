from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from app.api.courses import router as courses_router
from app.api.documents import router as documents_router
from app.api.chat import router as chat_router
from app.api.learning import router as learning_router
from app.config import settings
from app.db.session import engine, init_db
from app.llm.client import LLMError, chat


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # creates any missing tables
    try:
        from app.course_brain.loader import seed_demo_student
        from app.db.session import SessionLocal
        with SessionLocal() as db:
            seed_demo_student(db)
    except Exception:
        # Seeds can be loaded later; startup must still succeed.
        pass
    yield


app = FastAPI(title="Prism API", version="0.1.0", lifespan=lifespan)
app.include_router(courses_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(learning_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"], allow_headers=["*"],
)


@app.get("/api/health")
def health():
    """Is the backend up, and is the database working?"""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    tables = sorted(inspect(engine).get_table_names())
    return {"status": "ok", "database": settings.database_url.split(":")[0], "tables": len(tables)}


@app.get("/api/llm/ping")
async def llm_ping():
    """Phase 0 test: backend -> Ollama -> model reply."""
    try:
        reply = await chat("Reply with exactly these words: Prism is ready")
        return {"ok": True, "model": settings.llm_model, "reply": reply}
    except LLMError as e:
        return {"ok": False, "model": settings.llm_model, "error": str(e)}
