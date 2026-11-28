"""Agent 2: Candidate Intelligence (A) and Interview Coordination (B).

A. recommend(): category + review priority with explanation. Never rejects anyone.
B. suggest_slots(): ranks slots that Python has ALREADY confirmed are free. Never invents a time.
Neither function raises.
"""

import logging

from app.ai import client
from app.ai.grounding import check_recommendation
from app.ai.prompts import recommendation_prompt, slot_suggestion_prompt
from app.ai.structured_outputs import Recommendation, SlotSuggestionResult
from app.config import settings

logger = logging.getLogger(__name__)

MAX_SUGGESTIONS = 3


# ------------------------------------- A. Candidate intelligence -------------------------------------

def recommend(report: dict, job_snapshot: dict) -> dict:
    """Return {"recommendation": dict|None, "error": str|None}."""
    try:
        if client.is_fake():
            raw = _demo_recommendation(report)
        else:
            result = client.invoke_structured(
                Recommendation,
                recommendation_prompt.SYSTEM_PROMPT,
                recommendation_prompt.build_user_prompt(job_snapshot, report),
                timeout=settings.AI_TIMEOUT_SECONDS,
            )
            raw = result.model_dump()
        return {"recommendation": check_recommendation(raw, report), "error": None}
    except client.AIError as exc:
        logger.warning("Recommendation AI failed: %s", exc)
        return {"recommendation": None, "error": str(exc)}
    except Exception as exc:
        logger.exception("Recommendation processing failed")
        return {"recommendation": None, "error": f"Recommendation processing error: {type(exc).__name__}"}


def _demo_recommendation(report: dict) -> dict:
    cov = report["coverage"]
    total = max(cov["essential_total"], 1)
    if cov["essential_met"] == cov["essential_total"]:
        category, priority, rating = "strong_direct_match", "high", "strong"
    elif (cov["essential_met"] + cov["essential_partially_met"]) / total >= 0.5:
        category, priority, rating = "strong_potential", "medium", "moderate"
    else:
        category, priority, rating = "low_or_insufficient_evidence", "low", "unclear"
    dimension = {"rating": rating, "reason": "Demo mode: derived from requirement coverage only."}
    names = ["technical_skills", "relevant_experience", "project_quality", "domain_knowledge",
             "transferable_skills", "essential_requirements", "evidence_quality"]
    quotes = [{"requirement_id": f["requirement_id"], "quote": q}
              for f in report["requirement_findings"] for q in f["evidence"][:1]][:3]
    return {
        "category": category,
        "priority": priority,
        "dimensions": {name: dict(dimension) for name in names},
        "explanation": (f"DEMO MODE: {cov['essential_met']} of {cov['essential_total']} essential requirements "
                        f"show direct evidence. Configure Azure for a real assessment."),
        "key_evidence": quotes,
        "points_to_verify_in_interview": [f["requirement"] for f in report["requirement_findings"]
                                          if f["status"] != "met"][:3],
        "confidence": "low",
    }


# ------------------------------------- B. Interview coordination -------------------------------------

def suggest_slots(free_slots: list[dict], context: dict) -> dict:
    """Rank free slots. free_slots items: {"slot_id", "start_at", "end_at"} (ISO strings, already conflict-free).

    Returns {"suggestions": [...], "source": "ai"|"fallback"}.
    """
    if not free_slots:
        return {"suggestions": [], "source": "fallback"}
    by_id = {slot["slot_id"]: slot for slot in free_slots}

    if not client.is_fake():
        try:
            result = client.invoke_structured(
                SlotSuggestionResult,
                slot_suggestion_prompt.SYSTEM_PROMPT,
                slot_suggestion_prompt.build_user_prompt(free_slots, context),
                timeout=settings.AI_SHORT_TIMEOUT_SECONDS,
            )
            picks, seen = [], set()
            for pick in sorted(result.suggestions, key=lambda p: p.rank):
                # Python check: only slots from the list we supplied, no duplicates
                if pick.slot_id in by_id and pick.slot_id not in seen:
                    seen.add(pick.slot_id)
                    picks.append({**by_id[pick.slot_id], "rank": len(picks) + 1, "reason": pick.reason})
                if len(picks) == MAX_SUGGESTIONS:
                    break
            if picks:
                return {"suggestions": picks, "source": "ai"}
            logger.warning("Slot AI returned no valid slot IDs; using fallback")
        except Exception as exc:
            logger.warning("Slot suggestion AI failed, using fallback: %s", exc)

    earliest = sorted(free_slots, key=lambda s: s["start_at"])[:MAX_SUGGESTIONS]
    return {
        "suggestions": [{**slot, "rank": i, "reason": "One of the earliest free slots."}
                        for i, slot in enumerate(earliest, start=1)],
        "source": "fallback",
    }
