"""All Prism tables (see 'Data Model' in the project doc).
Lists and embeddings are stored as JSON so the same code works on SQLite now and PostgreSQL later."""
from datetime import datetime
from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


def pk(): return mapped_column(Integer, primary_key=True)
def fk(table): return mapped_column(Integer, ForeignKey(f"{table}.id"))
def now(): return mapped_column(DateTime, default=datetime.utcnow)


# ---------- Course Brain (written once per course) ----------
class Course(Base):
    __tablename__ = "courses"
    id: Mapped[int] = pk(); name: Mapped[str] = mapped_column(String(120))

class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = pk(); course_id: Mapped[int] = fk("courses"); name: Mapped[str] = mapped_column(String(80))

class SyllabusTopic(Base):
    __tablename__ = "syllabus_topics"
    id: Mapped[int] = pk(); subject_id: Mapped[int] = fk("subjects")
    parent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("syllabus_topics.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(160)); in_scope: Mapped[bool] = mapped_column(Boolean, default=True)

class Concept(Base):
    __tablename__ = "concepts"
    id: Mapped[int] = pk(); subject_id: Mapped[int] = fk("subjects")
    key: Mapped[str] = mapped_column(String(80), unique=True)          # e.g. "half_life"
    name: Mapped[str] = mapped_column(String(160)); definition: Mapped[str] = mapped_column(Text, default="")
    equations_latex: Mapped[list] = mapped_column(JSON, default=list)
    canonical_form: Mapped[str | None] = mapped_column(String(200), nullable=True)
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)

class TopicConcept(Base):  # which concepts a syllabus topic covers (decides in/out of syllabus)
    __tablename__ = "topic_concepts"
    id: Mapped[int] = pk(); topic_id: Mapped[int] = fk("syllabus_topics"); concept_id: Mapped[int] = fk("concepts")

class ConceptPrerequisite(Base):
    __tablename__ = "concept_prerequisites"
    id: Mapped[int] = pk(); concept_id: Mapped[int] = fk("concepts"); prerequisite_id: Mapped[int] = fk("concepts")

class ConceptLink(Base):
    __tablename__ = "concept_links"
    id: Mapped[int] = pk(); concept_a_id: Mapped[int] = fk("concepts"); concept_b_id: Mapped[int] = fk("concepts")
    link_type: Mapped[str] = mapped_column(String(20))                 # twin | false_friend | true_friend
    variable_mapping: Mapped[dict] = mapped_column(JSON, default=dict)
    breaks_note: Mapped[str] = mapped_column(Text, default="")         # "where the analogy breaks"
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

class Convention(Base):
    __tablename__ = "conventions"
    id: Mapped[int] = pk(); subject_id: Mapped[int] = fk("subjects")
    rule_key: Mapped[str] = mapped_column(String(80)); description: Mapped[str] = mapped_column(Text, default="")
    profile: Mapped[dict] = mapped_column(JSON, default=dict)

class Misconception(Base):
    __tablename__ = "misconceptions"
    id: Mapped[int] = pk(); concept_id: Mapped[int] = fk("concepts")
    key: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(Text); sympy_expr: Mapped[str | None] = mapped_column(String(300), nullable=True)
    explanation: Mapped[str] = mapped_column(Text, default="")        # shown to a student who picks an option built on this mistake

class Pattern(Base):
    __tablename__ = "patterns"
    id: Mapped[int] = pk(); concept_id: Mapped[int] = fk("concepts")
    key: Mapped[str] = mapped_column(String(80), unique=True); name: Mapped[str] = mapped_column(String(160))
    skeleton: Mapped[dict] = mapped_column(JSON, default=dict); param_ranges: Mapped[dict] = mapped_column(JSON, default=dict)
    contexts: Mapped[list] = mapped_column(JSON, default=list)
    exam_frequency: Mapped[float] = mapped_column(Float, default=0.0); difficulty: Mapped[int] = mapped_column(Integer, default=1)

class PastQuestion(Base):
    __tablename__ = "past_questions"
    id: Mapped[int] = pk(); pattern_id: Mapped[int] = fk("patterns")
    text: Mapped[str] = mapped_column(Text); year: Mapped[int | None] = mapped_column(Integer, nullable=True)

# ---------- Student ----------
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = pk(); name: Mapped[str] = mapped_column(String(80))
    course_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("courses.id"), nullable=True)
    onboarding_done: Mapped[bool] = mapped_column(Boolean, default=False); created_at: Mapped[datetime] = now()

# ---------- Prism Pass (once per PDF) ----------
class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = pk(); owner_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    filename: Mapped[str] = mapped_column(String(255)); sha256: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | processing | ready | failed
    pages: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = pk(); document_id: Mapped[int] = fk("documents"); page: Mapped[int] = mapped_column(Integer)
    bboxes: Mapped[list] = mapped_column(JSON, default=list); text: Mapped[str] = mapped_column(Text, default="")
    latex: Mapped[str | None] = mapped_column(Text, nullable=True)
    chunk_type: Mapped[str] = mapped_column(String(30), default="paragraph")  # paragraph | equation | example | figure
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)

class ChunkTag(Base):  # the student-free "tag layer"
    __tablename__ = "chunk_tags"
    id: Mapped[int] = pk(); chunk_id: Mapped[int] = fk("chunks")
    concept_ids: Mapped[list] = mapped_column(JSON, default=list); in_syllabus: Mapped[bool] = mapped_column(Boolean, default=True)
    notation_changes: Mapped[list] = mapped_column(JSON, default=list)
    contradiction_label: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contradiction_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    exam_heat: Mapped[int] = mapped_column(Integer, default=0)
    mentioned_concept_ids: Mapped[list] = mapped_column(JSON, default=list)   # concepts only mentioned, not taught
    tag_source: Mapped[str] = mapped_column(String(10), default="rules")      # rules | llm

# ---------- Practice ----------
class Question(Base):
    __tablename__ = "questions"
    id: Mapped[int] = pk(); pattern_id: Mapped[int] = fk("patterns"); axis: Mapped[str] = mapped_column(String(30))
    params: Mapped[dict] = mapped_column(JSON, default=dict); context: Mapped[str | None] = mapped_column(String(120), nullable=True)
    stem: Mapped[str] = mapped_column(Text); options: Mapped[list] = mapped_column(JSON, default=list)
    correct_option: Mapped[str] = mapped_column(String(4)); option_misconceptions: Mapped[dict] = mapped_column(JSON, default=dict)
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)

class Attempt(Base):
    __tablename__ = "attempts"
    id: Mapped[int] = pk(); user_id: Mapped[int] = fk("users"); question_id: Mapped[int] = fk("questions")
    option_chosen: Mapped[str] = mapped_column(String(4)); correct: Mapped[bool] = mapped_column(Boolean)
    confidence: Mapped[str] = mapped_column(String(12))                # sure | fairly | guessing
    time_taken: Mapped[float] = mapped_column(Float, default=0.0); created_at: Mapped[datetime] = now()

class Mastery(Base):
    __tablename__ = "mastery"
    id: Mapped[int] = pk(); user_id: Mapped[int] = fk("users"); concept_id: Mapped[int] = fk("concepts")
    mastery: Mapped[float] = mapped_column(Float, default=0.0)
    sure_total: Mapped[int] = mapped_column(Integer, default=0); sure_correct: Mapped[int] = mapped_column(Integer, default=0)
    blind_spot: Mapped[bool] = mapped_column(Boolean, default=False)

class PatternProgress(Base):
    __tablename__ = "pattern_progress"
    id: Mapped[int] = pk(); user_id: Mapped[int] = fk("users"); pattern_id: Mapped[int] = fk("patterns")
    variants_correct: Mapped[int] = mapped_column(Integer, default=0); axes_covered: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="fog")     # fog | explored | cleared | purple

# ---------- Learning aids ----------
class Refresher(Base):
    __tablename__ = "refreshers"
    id: Mapped[int] = pk(); chunk_id: Mapped[int] = fk("chunks"); kind: Mapped[str] = mapped_column(String(20))
    content: Mapped[dict] = mapped_column(JSON, default=dict)

class Flashcard(Base):
    __tablename__ = "flashcards"
    id: Mapped[int] = pk(); user_id: Mapped[int] = fk("users"); card_type: Mapped[str] = mapped_column(String(20))
    concept_ids: Mapped[list] = mapped_column(JSON, default=list); prompts: Mapped[list] = mapped_column(JSON, default=list)
    answer: Mapped[str] = mapped_column(Text, default="")

class FlashcardReview(Base):
    __tablename__ = "flashcard_reviews"
    id: Mapped[int] = pk(); flashcard_id: Mapped[int] = fk("flashcards")
    fsrs_state: Mapped[dict] = mapped_column(JSON, default=dict); rating: Mapped[int] = mapped_column(Integer)
    reviewed_at: Mapped[datetime] = now()

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = pk(); user_id: Mapped[int] = fk("users"); document_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("documents.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(12)); content: Mapped[str] = mapped_column(Text); created_at: Mapped[datetime] = now()
