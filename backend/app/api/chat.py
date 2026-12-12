from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat.service import build_chat_context
from app.db import models as m
from app.db.session import get_db
from app.llm.client import LLMError, chat as ollama_chat

router = APIRouter(prefix="/api")


class ChatRequest(BaseModel):
    student_id: int
    document_id: int
    message: str = Field(min_length=1, max_length=2000)
    chunk_id: int | None = None          # the section the student has open, if any


@router.post("/chat")
async def chat(request: ChatRequest, db: Session = Depends(get_db)):
    try:
        context = build_chat_context(db, request.student_id, request.document_id, request.message, request.chunk_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc))

    db.add(m.ChatMessage(
        user_id=request.student_id,
        document_id=request.document_id,
        role="user",
        content=request.message,
    ))
    db.commit()

    system = (
        "You are Prism, a concise educational tutor. Ground every answer in the supplied context. "
        "When evidence is missing, say so explicitly. Never invent unsupported facts."
    )
    try:
        answer = await ollama_chat(context.prompt, system=system, temperature=0.2)
    except LLMError as exc:
        raise HTTPException(502, str(exc))

    source_suffix = ""
    if context.source_pages:
        source_suffix = f"\n\nSources: pages {', '.join(str(page) for page in context.source_pages)}"
    db.add(m.ChatMessage(
        user_id=request.student_id,
        document_id=request.document_id,
        role="assistant",
        content=answer + source_suffix,
    ))
    db.commit()
    return {"answer": answer, "source_pages": context.source_pages}


@router.get("/chat/history")
def chat_history(student_id: int, document_id: int, db: Session = Depends(get_db)):
    if db.get(m.User, student_id) is None:
        raise HTTPException(404, "Student not found")
    if db.get(m.Document, document_id) is None:
        raise HTTPException(404, "Document not found")
    messages = db.scalars(
        select(m.ChatMessage)
        .where(m.ChatMessage.user_id == student_id, m.ChatMessage.document_id == document_id)
        .order_by(m.ChatMessage.created_at, m.ChatMessage.id)
    ).all()
    return {
        "messages": [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "created_at": message.created_at.isoformat(),
            }
            for message in messages
        ]
    }
