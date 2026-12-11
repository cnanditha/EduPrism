import asyncio
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api import chat as chat_api
from app.course_brain.loader import load_into_db, read_seed_files, seed_demo_student
from app.db import models as m
from app.db.session import Base, get_db
from app.prism_pass.pipeline import process_document, register_pdf, tag_document


ROOT = Path(__file__).resolve().parents[2]
SEEDS = ROOT / "data" / "seeds" / "demo"
RADIOACTIVITY = ROOT / "data" / "demo_pdfs" / "radioactivity.pdf"


def test_chat_retrieves_radioactivity_context_and_saves_history(tmp_path, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        load_into_db(db, read_seed_files(SEEDS))
        seed_demo_student(db)
        doc, _ = register_pdf(db, RADIOACTIVITY.name, RADIOACTIVITY.read_bytes())
        process_document(db, doc.id)
        asyncio.run(tag_document(db, doc.id, use_llm=False))
        student = db.scalar(select(m.User).where(m.User.name == "Demo Student"))

        app = FastAPI()
        app.include_router(chat_api.router)

        def override_db():
            yield db

        app.dependency_overrides[get_db] = override_db
        captured = {}

        async def fake_chat(prompt, system=None, temperature=0.2):
            captured["prompt"] = prompt
            captured["system"] = system
            return "Radioactive decay and first-order kinetics share the same exponential pattern."

        monkeypatch.setattr(chat_api, "ollama_chat", fake_chat)

        with TestClient(app) as client:
            response = client.post("/api/chat", json={
                "student_id": student.id,
                "document_id": doc.id,
                "message": "How does first-order chemical kinetics relate to radioactive decay?",
            })
            assert response.status_code == 200
            body = response.json()
            assert body["answer"].startswith("Radioactive decay")
            assert body["source_pages"]
            assert "radioactive_decay_law" in captured["prompt"]
            assert "first_order_integrated" in captured["prompt"]
            assert "STUDENT MASTERY" in captured["prompt"]
            assert "GROUNDING RULES" in captured["prompt"]

            history = client.get(
                "/api/chat/history",
                params={"student_id": student.id, "document_id": doc.id},
            )
            assert history.status_code == 200
            messages = history.json()["messages"]
            assert [message["role"] for message in messages] == ["user", "assistant"]
            assert "Sources: pages" in messages[-1]["content"]

        assert db.scalar(select(m.ChatMessage).where(m.ChatMessage.user_id == student.id)) is not None
