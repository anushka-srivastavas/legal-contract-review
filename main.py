"""
Legal Contract Review & Compliance - backend.
Stage 1: policies + scoring engine.
Stage 2: PDF upload -> clause extraction.
Stage 3: AI-driven clause review (DeepSeek "analyst" role) + safety checks.
Stage 4: SQLite audit log + human-in-the-loop (HITL) approve/reject.
Stage 5: RAG chatbot for Q&A over an uploaded contract.
"""
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, Literal, Optional

from policies import POLICIES, TOTAL_WEIGHT, compute_risk_score
from extraction import extract_clauses
from review_engine import review_contract
import db
import rag

app = FastAPI(title="Legal Contract Review & Compliance", version="0.5.0")
db.init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "https://legal-contract-review-frontend.onrender.com"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/policies")
def get_policies():
    return {"total_weight": TOTAL_WEIGHT, "policies": POLICIES}


# Status vocabulary per the glossary:
#   compliant, acceptable, conflicting  -> set by the LLM (analyst role)
#   missing, silent_ok                  -> set when no clause addresses the topic
#   needs_review                        -> system override: AI quote couldn't be verified
#   needs_lawyer_check                  -> system override: red-flag tripwire fired
Verdict = Literal[
    "compliant", "acceptable", "conflicting",
    "missing", "silent_ok",
    "needs_review", "needs_lawyer_check",
]


class ScoreRequest(BaseModel):
    verdicts: Dict[str, Verdict]


@app.post("/score")
def score(req: ScoreRequest):
    return compute_risk_score(req.verdicts)


@app.post("/contracts/upload")
async def upload_contract(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported right now.")
    pdf_bytes = await file.read()
    try:
        clauses = extract_clauses(pdf_bytes)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not read this PDF: {e}")
    return {"filename": file.filename, "clause_count": len(clauses), "clauses": clauses}


@app.post("/contracts/review")
async def review_contract_endpoint(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported right now.")
    pdf_bytes = await file.read()
    try:
        clauses = extract_clauses(pdf_bytes)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not read this PDF: {e}")

    verdicts_detail = review_contract(clauses)
    verdicts_only = {pid: v["status"] for pid, v in verdicts_detail.items()}
    risk = compute_risk_score(verdicts_only)

    # Save as "pending_approval" - the AI's judgment doesn't count as final
    # until a human approves it below.
    review_id = db.save_review(file.filename, len(clauses), clauses, verdicts_detail, risk)

    # Index this contract's clauses for the Q&A chatbot right away, so the
    # chat endpoint is ready the moment the report screen loads.
    rag.ingest_contract(review_id, clauses)

    # Re-fetch from the DB rather than building the response by hand, so this
    # endpoint returns the exact same shape as GET /reviews/{id} and
    # POST /reviews/{id}/decide - the frontend only ever has to handle one shape.
    return db.get_review(review_id)


@app.get("/reviews")
def list_reviews():
    """Summary list of every review ever run - for a 'past reviews' screen."""
    return {"reviews": db.list_reviews()}


@app.get("/reviews/{review_id}")
def get_review(review_id: str):
    review = db.get_review(review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="No review found with that ID.")
    return review


class DecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    decided_by: str
    notes: Optional[str] = None


@app.post("/reviews/{review_id}/decide")
def decide_review(review_id: str, req: DecisionRequest):
    """The human-in-the-loop gate: a named reviewer approves or rejects the
    AI's output. A review can only be decided once - this is what makes the
    final report trustworthy as an audit record."""
    updated = db.decide_review(review_id, req.decision, req.decided_by, req.notes)
    if updated is None:
        existing = db.get_review(review_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="No review found with that ID.")
        raise HTTPException(
            status_code=409,
            detail=f"This review was already decided ({existing['status']} by {existing['decided_by']}).",
        )
    return updated


class ChatRequest(BaseModel):
    question: str


@app.post("/reviews/{review_id}/chat")
def chat_with_contract(review_id: str, req: ChatRequest):
    """Q&A over one specific contract's text, grounded in retrieved clauses
    (never a free-floating answer from the model's own memory)."""
    review = db.get_review(review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="No review found with that ID.")

    # Only embed if not already done - re-embedding on every chat call is
    # what was causing out-of-memory crashes on longer contracts. We still
    # ingest lazily here (not just at upload) to cover a review from before
    # chat existed, or one whose in-memory index got wiped by a restart.
    if not rag.is_ingested(review_id):
        rag.ingest_contract(review_id, review["clauses"])

    result = rag.answer_question(review_id, req.question)
    return result
