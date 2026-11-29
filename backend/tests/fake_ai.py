"""A stand-in for the Azure AI call, used ONLY by the automated tests.

The real app always calls Azure. Tests replace `app.ai.client.invoke_structured` with `fake_invoke_structured`
(see conftest.py) so they run offline, for free, and give the same answer every time.
It reads the same prompts the real model would receive and returns an object of the requested schema.
"""

import json
import re

from app.ai.structured_outputs import Recommendation, ScreeningReport, SlotSuggestionResult, TrackingAssessment

_STOP_WORDS = {"and", "the", "with", "for", "experience", "years", "year", "using", "knowledge", "strong",
               "good", "ability", "skills", "skill", "working", "work", "least", "plus", "of", "in"}


def fake_invoke_structured(schema, system_prompt, user_prompt, timeout):
    if schema is ScreeningReport:
        return ScreeningReport.model_validate(_screening(user_prompt))
    if schema is Recommendation:
        return Recommendation.model_validate(_recommendation(user_prompt))
    if schema is SlotSuggestionResult:
        return SlotSuggestionResult.model_validate(_slots(user_prompt))
    if schema is TrackingAssessment:
        return TrackingAssessment.model_validate(_tracking(user_prompt))
    raise AssertionError(f"Unexpected schema in tests: {schema}")


def _screening(prompt: str) -> dict:
    requirements = [{"id": m.group(1), "is_essential": m.group(2) == "ESSENTIAL", "text": m.group(3)}
                    for m in re.finditer(r"^- (R\d+) \((ESSENTIAL|nice to have)\): (.+)$", prompt, re.MULTILINE)]
    resume = prompt.split("<<<RESUME_START>>>\n", 1)[1].split("\n<<<RESUME_END>>>", 1)[0]
    sentences = [s.strip() for s in re.split(r"[\n.;•]", resume) if len(s.strip()) > 15]
    findings, skills = [], []
    for r in requirements:
        words = [w for w in re.findall(r"[a-z+#]{3,}", r["text"].lower()) if w not in _STOP_WORDS]
        hits = [s for s in sentences if any(w in s.lower() for w in words)]
        status = "met" if len(hits) >= 2 else "partially_met" if hits else "unclear"
        evidence = [h[:300] for h in hits[:2]]
        findings.append({"requirement_id": r["id"], "requirement": r["text"], "is_essential": r["is_essential"],
                         "status": status, "evidence": evidence, "reasoning": "Test stand-in: text overlap."})
        if hits:
            skills.append({"skill": r["text"][:80], "category": "technical", "evidence": evidence[:1]})
    return {
        "summary": "Test stand-in screening.", "relevant_skills": skills, "relevant_experience": [],
        "projects": [], "achievements": [], "transferable_skills": [], "requirement_findings": findings,
        "strengths": [f["requirement"] for f in findings if f["status"] == "met"][:5],
        "concerns": [f["requirement"] for f in findings if f["status"] == "unclear"][:5],
        "confidence": "medium", "uncertainty_notes": [], "overall_assessment": "Test stand-in.",
    }


def _recommendation(prompt: str) -> dict:
    report = json.loads(prompt.split("SCREENING REPORT\n", 1)[1])
    cov = report["coverage"]
    total = max(cov["essential_total"], 1)
    if cov["essential_met"] == cov["essential_total"]:
        category, priority, rating = "strong_direct_match", "high", "strong"
    elif (cov["essential_met"] + cov["essential_partially_met"]) / total >= 0.5:
        category, priority, rating = "strong_potential", "medium", "moderate"
    else:
        category, priority, rating = "low_or_insufficient_evidence", "low", "unclear"
    names = ["technical_skills", "relevant_experience", "project_quality", "domain_knowledge",
             "transferable_skills", "essential_requirements", "evidence_quality"]
    return {
        "category": category, "priority": priority,
        "dimensions": {n: {"rating": rating, "reason": "Test stand-in."} for n in names},
        "explanation": "Test stand-in recommendation.",
        "key_evidence": [{"requirement_id": f["requirement_id"], "quote": q}
                         for f in report["requirement_findings"] for q in f["evidence"][:1]][:3],
        "points_to_verify_in_interview": [], "confidence": "medium",
    }


def _slots(prompt: str) -> dict:
    free = json.loads(prompt.split("FREE SLOTS\n", 1)[1])
    earliest = sorted(free, key=lambda s: s["start_at"])[:3]
    return {"suggestions": [{"slot_id": s["slot_id"], "rank": i, "reason": "Test stand-in: earliest slot."}
                            for i, s in enumerate(earliest, start=1)]}


def _tracking(prompt: str) -> dict:
    context = json.loads(prompt.split("INTERVIEW HISTORY\n", 1)[1])
    eligible = context.get("follow_up_eligible", False)
    return {
        "situation_summary": "Test stand-in: the interview was missed.",
        "recommended_action": "offer_follow_up" if eligible else "close_application",
        "reason": "Test stand-in.",
        "draft_message_to_candidate": "Would you like another time?" if eligible else None,
    }
