"""
Stage 3: the actual AI review step.
For each of the 10 policies, finds the clause in the contract most likely to
address it (simple keyword match for now), asks the LLM to classify it, then
runs two safety checks that are NEVER delegated to the LLM:
  1. Quote verification - the LLM's claimed evidence quote must actually
     appear in the extracted clause text, or the status is downgraded to
     "needs_review".
  2. Red-flag tripwire - a deterministic keyword check; if a known risky
     phrase appears in the clause but the LLM didn't flag it as conflicting,
     the status is escalated to "needs_lawyer_check" regardless of what the
     LLM said.

Models are referred to by ROLE (analyst / judge / embed), not by a hardcoded
model name, so swapping providers (Groq -> DeepSeek API -> local Ollama) is
a config change in model_config.py, not a code change here.
"""
import json
import re
from policies import POLICIES

from model_config import get_client, MODEL_ROLES


def _best_candidate(policy: dict, clauses: list[dict]) -> dict | None:
    """Score each extracted clause against this policy's look_for keywords,
    return the best-scoring clause (or None if nothing scores above 0)."""
    best, best_score = None, 0
    for clause in clauses:
        text_low = (clause.get("heading") or "" + " " + clause.get("text", "")).lower()
        text_low = clause.get("text", "").lower()
        score = sum(1 for kw in policy["look_for"] if kw.lower() in text_low)
        if score > best_score:
            best, best_score = clause, score
    return best


PROMPT_TEMPLATE = """You are a contract-review analyst for a payroll provider.

Policy being checked: {policy_name}
What the client wants (ideal): {ideal}
What the client can accept (acceptable): {acceptable}
What the client cannot accept (conflicting): {conflicting}

Clause from the client's contract:
\"\"\"
{clause_text}
\"\"\"

Classify this clause against the policy above. Respond with ONLY a JSON object,
no other text, in exactly this shape:
{{"status": "compliant" | "acceptable" | "conflicting", "quote": "<the exact sentence from the clause above that supports your classification, copied verbatim>", "reasoning": "<one sentence>"}}
"""


def _call_llm(policy: dict, clause_text: str) -> dict:
    client = get_client()
    prompt = PROMPT_TEMPLATE.format(
        policy_name=policy["name"],
        ideal=policy["ideal"],
        acceptable=policy["acceptable"],
        conflicting=policy["conflicting"],
        clause_text=clause_text,
    )
    resp = client.chat.completions.create(
        model=MODEL_ROLES["analyst"],
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    raw = resp.choices[0].message.content.strip()
    # Models sometimes wrap JSON in ```json fences despite instructions - strip those.
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    return json.loads(raw)


def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def _verify_quote(quote: str, clause_text: str) -> bool:
    return _normalize(quote) in _normalize(clause_text)


def _tripwire_hit(policy: dict, clause_text: str) -> bool:
    low = clause_text.lower()
    return any(phrase.lower() in low for phrase in policy.get("red_flag_phrases", []))


def review_contract(clauses: list[dict]) -> dict:
    """Returns { policy_id: {status, quote, page, reasoning, clause_heading} }"""
    results = {}
    for policy in POLICIES:
        pid = policy["id"]
        candidate = _best_candidate(policy, clauses)

        if candidate is None:
            results[pid] = {
                "status": policy["if_silent"],  # "missing" or "silent_ok"
                "quote": None,
                "page": None,
                "reasoning": "No clause found addressing this topic.",
                "clause_heading": None,
            }
            continue

        try:
            llm_out = _call_llm(policy, candidate["text"])
            status = llm_out.get("status")
            quote = llm_out.get("quote", "")
            reasoning = llm_out.get("reasoning", "")

            if status not in ("compliant", "acceptable", "conflicting"):
                status = "needs_review"
            elif not _verify_quote(quote, candidate["text"]):
                status = "needs_review"
                reasoning = f"(Quote could not be verified against the PDF text) {reasoning}"
            elif status in ("compliant", "acceptable") and _tripwire_hit(policy, candidate["text"]):
                status = "needs_lawyer_check"
                reasoning = f"(Red-flag tripwire: risky wording detected despite AI classification) {reasoning}"

        except Exception as e:
            status = "needs_review"
            quote, reasoning = None, f"AI call failed: {e}"

        results[pid] = {
            "status": status,
            "quote": quote,
            "page": candidate.get("page"),
            "reasoning": reasoning,
            "clause_heading": candidate.get("heading"),
        }

    return results
