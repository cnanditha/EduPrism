import asyncio
from collections import Counter
from pathlib import Path

import httpx
from sqlalchemy import create_engine, delete, inspect, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import models as m
from app.db import session as session_module
from app.db.session import Base
from app.llm import client as llm
from app.prism_pass.parse import parse_pdf
from app.prism_pass.pipeline import process_document, register_pdf

PDFS = Path(__file__).resolve().parents[2] / "data" / "demo_pdfs"
RADIO = PDFS / "radioactivity.pdf"
THERMO = PDFS / "thermodynamics_first_law_reference.pdf"


def test_radioactivity_is_cut_into_the_right_kinds_of_chunk():
    blocks = parse_pdf(RADIO)
    kinds = Counter(b.chunk_type for b in blocks)
    assert kinds["title"] == 1
    assert kinds["heading"] == 6
    assert kinds["equation"] == 8
    assert kinds["example"] == 2
    assert not any("page 1" in b.text or "page 2" in b.text for b in blocks)  # footers dropped
    decay_law = next(b for b in blocks if b.text.startswith("N = N₀ e^"))
    assert decay_law.chunk_type == "equation" and decay_law.page == 1
    continued_paragraph = next(b for b in blocks if b.text.startswith("The activity R"))
    assert continued_paragraph.text.endswith("number of undecayed nuclei.")
    assert [box["page"] for box in continued_paragraph.bboxes] == [1, 2]
    assert all(0 <= b.x0 < b.x1 <= 1 and 0 <= b.y0 < b.y1 <= 1 for b in blocks)  # boxes are page fractions


def test_thermo_notes_keep_the_physics_sign_convention_text():
    texts = [b.text for b in parse_pdf(THERMO)]
    assert "ΔU = Q − W" in texts
    assert any("μ" in t for t in texts)


def test_pipeline_saves_chunks_and_skips_duplicates(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        doc, dup = register_pdf(db, "radioactivity.pdf", RADIO.read_bytes())
        assert not dup
        process_document(db, doc.id)
        db.refresh(doc)
        assert doc.status == "ready" and doc.pages == 2
        chunks = db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc.id)).all()
        assert len(chunks) == 29
        continued_paragraph = next(c for c in chunks if c.text.startswith("The activity R"))
        assert [box["page"] for box in continued_paragraph.bboxes] == [1, 2]
        again, dup2 = register_pdf(db, "copy-of-the-same-file.pdf", RADIO.read_bytes())
        assert dup2 and again.id == doc.id  # same fingerprint: reused, not re-processed


def test_unreadable_pdf_is_marked_failed_not_crashed(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        doc, _ = register_pdf(db, "bad.pdf", b"%PDF-1.4 this is not a real pdf")
        process_document(db, doc.id)
        db.refresh(doc)
        assert doc.status == "failed" and doc.error


def test_upload_api_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    import os
    os.environ.setdefault("DATABASE_URL", "sqlite:///./test_prism.db")
    from fastapi.testclient import TestClient
    from app.db.session import SessionLocal
    from app.main import app
    with TestClient(app) as c:
        with SessionLocal() as db:  # start clean
            db.execute(delete(m.ChunkTag)); db.execute(delete(m.Chunk)); db.execute(delete(m.Document)); db.commit()
        up = c.post("/api/documents", files={"file": ("radioactivity.pdf", RADIO.read_bytes(), "application/pdf")}).json()
        assert up["duplicate"] is False
        info = c.get(f"/api/documents/{up['id']}").json()
        assert info["status"] == "ready" and info["by_type"]["equation"] == 8
        assert c.post("/api/documents", files={"file": ("x.pdf", RADIO.read_bytes(), "application/pdf")}).json()["duplicate"] is True
        assert c.post("/api/documents", files={"file": ("notes.txt", b"hello", "text/plain")}).status_code == 400
        chunks = c.get(f"/api/documents/{up['id']}/chunks").json()
        assert chunks[0]["type"] == "title" and chunks[0]["bbox"]["x0"] < chunks[0]["bbox"]["x1"]
        continued_paragraph = next(chunk for chunk in chunks if chunk["text"].startswith("The activity R"))
        assert [box["page"] for box in continued_paragraph["bboxes"]] == [1, 2]
        assert c.get(f"/api/documents/{up['id']}/file").status_code == 200


def test_new_columns_are_added_without_deleting_the_database(monkeypatch):
    old = create_engine("sqlite://")
    with old.begin() as conn:  # a 'documents' table as it was BEFORE the error column existed
        conn.execute(text("CREATE TABLE documents (id INTEGER PRIMARY KEY, owner_id INTEGER, filename VARCHAR(255), sha256 VARCHAR(64), status VARCHAR(20), pages INTEGER)"))
    monkeypatch.setattr(session_module, "engine", old)
    session_module._add_missing_columns()
    assert "error" in {c["name"] for c in inspect(old).get_columns("documents")}


def test_llm_client_uses_native_api_and_cleans_control_words(monkeypatch):
    seen = {}

    async def fake_post(self, url, json=None, **kw):
        seen["url"], seen["json"] = url, json
        return httpx.Response(200, json={"message": {"content": "<think>hmm</think>Prism is ready /no_think"}}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    reply = asyncio.run(llm.chat("Say it"))
    assert reply == "Prism is ready"
    assert seen["url"].endswith("/api/chat") and "/v1" not in seen["url"]
    assert seen["json"]["think"] is False and seen["json"]["stream"] is False
    assert "/no_think" not in seen["json"]["messages"][-1]["content"]
