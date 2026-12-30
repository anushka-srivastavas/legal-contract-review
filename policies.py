"""
the Provider's 10 standard contract-review policies (client standards).
Terminology aligned to the reference project's own glossary:
  - Band: Low (0-20) / Medium (21-45) / High (46-70) / Critical (71-100)
  - Status per rule: compliant / acceptable / silent_ok / missing / conflicting
    (plus two system-only safety statuses added on top, not set by the LLM:
     needs_review, needs_lawyer_check - see review_engine.py)
  - Critical rule (P1-P3, weight 5): if status is "missing" or "conflicting",
    the floor rule forces the band to at least High.
  - "if_silent": per-rule setting - when the contract doesn't mention this topic
    at all, is that risky ("missing") or fine ("silent_ok")?
  - "look_for": keywords used later for hybrid retrieval (RAG re-ranking) and
    as a hint for the AI when classifying a clause.
  - "red_flag_phrases": deterministic tripwire words - if any appear in a clause
    assigned to this policy but the LLM didn't flag it as conflicting, the
    system escalates it to "needs_lawyer_check" regardless of what the LLM said.
"""

POLICIES = [
    {
        "id": "P1",
        "name": "Limitation of liability",
        "weight": 5,
        "critical": True,
        "if_silent": "missing",  # no cap mentioned = risky
        "ideal": "Liability capped at 12 months of fees paid (18 months for data breach claims).",
        "acceptable": "A liability cap exists but is higher than 12/18 months of fees, or uses a different reasonable formula.",
        "conflicting": "Unlimited liability for all losses, or no cap mentioned at all.",
        "look_for": ["liability", "aggregate liability", "cap", "limitation of liability", "consequential losses"],
        "red_flag_phrases": ["unlimited liability", "uncapped", "no limit", "without limitation"],
    },
    {
        "id": "P2",
        "name": "Indemnification",
        "weight": 5,
        "critical": True,
        "if_silent": "missing",
        "ideal": "Each party indemnifies the other for third-party claims only to the extent caused by its own breach.",
        "acceptable": "Indemnification is mutual but worded broadly, without a clear 'to the extent caused by breach' limit.",
        "conflicting": "the Provider must indemnify the client against any and all claims regardless of fault.",
        "look_for": ["indemnify", "indemnification", "hold harmless", "third-party claim"],
        "red_flag_phrases": ["any and all claims", "regardless of fault", "regardless of cause"],
    },
    {
        "id": "P3",
        "name": "Security incident notification",
        "weight": 5,
        "critical": True,
        "if_silent": "missing",
        "ideal": "the Provider must notify the client within 24 hours of confirming a security incident.",
        "acceptable": "Notification window is longer than 24 hours but still within a reasonable business day or two (e.g. up to 18-36 hours).",
        "conflicting": "Notification window is unreasonably short (e.g. 4 hours) or not mentioned at all.",
        "look_for": ["security incident", "breach notice", "data breach", "notify", "notification"],
        "red_flag_phrases": ["immediately notify", "within 1 hour", "within one hour", "within 4 hours", "within four hours"],
    },
    {
        "id": "P4",
        "name": "Service levels & service credits",
        "weight": 4,
        "critical": False,
        "if_silent": "silent_ok",  # no SLA mentioned = acceptable gap for a small contract
        "ideal": "99.5% monthly uptime commitment; service credits are the client's sole remedy for missed uptime.",
        "acceptable": "A different uptime % (e.g. 99.9%) with credits as sole remedy.",
        "conflicting": "Service credits are offered in addition to (not instead of) separate damages claims.",
        "look_for": ["uptime", "service level", "SLA", "service credit"],
        "red_flag_phrases": ["in addition to any other remedy", "without prejudice to other remedies"],
    },
    {
        "id": "P5",
        "name": "Audit & inspection rights",
        "weight": 3,
        "critical": False,
        "if_silent": "silent_ok",
        "ideal": "Client may audit once every 12 months with 30 days' written notice.",
        "acceptable": "Audit allowed once every 12 months with at least 15 days' written notice.",
        "conflicting": "Client can enter/audit unannounced, with no notice period required.",
        "look_for": ["audit", "inspection", "inspect", "data center"],
        "red_flag_phrases": ["unannounced", "without notice", "at any time without prior notice"],
    },
    {
        "id": "P6",
        "name": "Return and deletion of data",
        "weight": 3,
        "critical": False,
        "if_silent": "missing",  # what happens to client data on exit matters, even for a small deal
        "ideal": "All client data returned and deleted (including backups) within 30 days of contract end.",
        "acceptable": "Data returned/deleted within 30-60 days.",
        "conflicting": "Requires deleting all data including backups within an unreasonably short window (e.g. 3 days), or no deletion commitment at all.",
        "look_for": ["return of data", "deletion of data", "destroy data", "backup"],
        "red_flag_phrases": ["within 24 hours", "within 3 days", "within three days", "immediately upon termination"],
    },
    {
        "id": "P7",
        "name": "Confidentiality",
        "weight": 3,
        "critical": False,
        "if_silent": "missing",
        "ideal": "Confidentiality obligations survive 3 years after contract end.",
        "acceptable": "Survives for a different but reasonable period (1-5 years).",
        "conflicting": "No confidentiality obligation at all, or client may publish the Provider's internal security reports.",
        "look_for": ["confidential", "confidentiality", "non-public information", "NDA"],
        "red_flag_phrases": ["may publish", "may disclose publicly"],
    },
    {
        "id": "P8",
        "name": "Fees, invoicing, and payment",
        "weight": 4,
        "critical": False,
        "if_silent": "missing",
        "ideal": "Payment due within 30 days of invoice.",
        "acceptable": "Payment due within 31-50 days.",
        "conflicting": "Payment due in 90+ days, or made conditional on vague 'client satisfaction'.",
        "look_for": ["invoice", "payment", "fees", "due date"],
        "red_flag_phrases": ["subject to satisfaction", "90 days", "ninety (90) days"],
    },
    {
        "id": "P9",
        "name": "Term and termination",
        "weight": 3,
        "critical": False,
        "if_silent": "missing",
        "ideal": "Either party may terminate with 90 days' written notice.",
        "acceptable": "Termination allowed with 45-89 days' notice.",
        "conflicting": "Termination allowed within 15 days or less, especially paired with a full-refund obligation on the Provider.",
        "look_for": ["termination", "terminate", "notice period", "termination for convenience"],
        "red_flag_phrases": ["within 15 days", "full refund", "immediate termination"],
    },
    {
        "id": "P10",
        "name": "Governing law",
        "weight": 2,
        "critical": False,
        "if_silent": "missing",
        "ideal": "Governed by the laws of India, courts of Bengaluru.",
        "acceptable": "Governed by the laws of India, courts of a different Indian city (e.g. New Delhi).",
        "conflicting": "Governed by a foreign jurisdiction's laws/courts (e.g. England, Singapore).",
        "look_for": ["governing law", "jurisdiction", "courts of", "arbitration", "arbitration seat"],
        "red_flag_phrases": ["laws of england", "laws of singapore", "courts of london", "courts of singapore"],
    },
]

TOTAL_WEIGHT = sum(p["weight"] for p in POLICIES)
POLICY_BY_ID = {p["id"]: p for p in POLICIES}

RISK_BANDS = [
    (0, 20, "Low"),
    (21, 45, "Medium"),
    (46, 70, "High"),
    (71, 100, "Critical"),
]

# Statuses the LLM is allowed to assign to a clause it actually found.
LLM_STATUSES = {"compliant", "acceptable", "conflicting"}
# Statuses the system (never the LLM) assigns.
SYSTEM_STATUSES = {"missing", "silent_ok", "needs_review", "needs_lawyer_check"}


def risk_band(score: float) -> str:
    for lo, hi, label in RISK_BANDS:
        if lo <= score <= hi:
            return label
    return "Critical"


def compute_risk_score(verdicts: dict) -> dict:
    """
    verdicts: { policy_id: status }
    status in {"compliant", "acceptable", "silent_ok", "missing", "conflicting",
               "needs_review", "needs_lawyer_check"}

    Scoring:
      compliant      -> 0 points
      acceptable     -> weight / 2
      conflicting    -> weight (full)
      missing        -> weight (full) - silence that IS risky for this rule
      silent_ok      -> not counted at all (doesn't touch score or denominator)
      needs_review / needs_lawyer_check -> treated as conflicting for scoring
          purposes (conservative: assume the worst until a human clears it),
          but kept distinguishable in the breakdown so the UI can show "pending".

    Critical floor (P1-P3): if status is "missing" or "conflicting" (or either
    safety status, since those are unresolved risk), band is forced to at
    least High.
    """
    points = 0.0
    counted_weight = 0.0
    floor_hit = False
    breakdown = []

    for policy in POLICIES:
        pid = policy["id"]
        status = verdicts.get(pid, "silent_ok")
        weight = policy["weight"]

        if status == "silent_ok":
            breakdown.append({"id": pid, "name": policy["name"], "status": status, "points": None})
            continue

        counted_weight += weight
        if status == "compliant":
            p = 0.0
        elif status == "acceptable":
            p = weight / 2.0
        elif status in ("conflicting", "missing", "needs_review", "needs_lawyer_check"):
            p = float(weight)
            if policy["critical"]:
                floor_hit = True
        else:
            raise ValueError(f"Unknown status '{status}' for policy {pid}")

        points += p
        breakdown.append({"id": pid, "name": policy["name"], "status": status, "points": p, "weight": weight})

    score = round((points / counted_weight) * 100, 1) if counted_weight > 0 else 0.0
    band = risk_band(score)
    if floor_hit and band in ("Low", "Medium"):
        band = "High"

    return {
        "score": score,
        "band": band,
        "floor_hit": floor_hit,
        "points": points,
        "counted_weight": counted_weight,
        "breakdown": breakdown,
    }
