"""Agent 1: Resume Intelligence and Screening.

Input: extracted resume text + a snapshot of the job. Output: a grounded screening report.
This function never raises: an AI failure becomes status "failed" with an error message.
"""

import logging
import re

from app.ai import client
from app.ai.grounding import ground_report
from app.ai.prompts import screening_prompt
from app.ai.structured_outputs import ScreeningReport
from app.config import settings

logger = logging.getLogger(__name__)

PROMPT_VERSION = screening_prompt.PROMPT_VERSION


def screen_resume(resume_text: str, job_snapshot: dict) -> dict:
    """Return {"status": "succeeded"|"failed", "report": dict|None, "error": str|None}."""
    try:
        if client.is_fake():
            raw = _demo_report(resume_text, job_snapshot)
        else:
            result = client.invoke_structured(
                ScreeningReport,
                screening_prompt.SYSTEM_PROMPT,
                screening_prompt.build_user_prompt(job_snapshot, resume_text),
                timeout=settings.AI_TIMEOUT_SECONDS,
            )
            raw = result.model_dump()
        report = ground_report(raw, resume_text, job_snapshot["requirements"])
        return {"status": "succeeded", "report": report, "error": None}
    except client.AIError as exc:
        logger.warning("Screening AI failed: %s", exc)
        return {"status": "failed", "report": None, "error": str(exc)}
    except Exception as exc:  # unexpected problem in our own processing of the answer
        logger.exception("Screening processing failed")
        return {"status": "failed", "report": None, "error": f"Screening processing error: {type(exc).__name__}"}


# ---------------------------------------------------------------------------------------------
# Demo mode (AI_PROVIDER=fake): a simple stand-in so the app and tests run without Azure.
# It is NOT the real screening logic and is clearly labelled in the report.
# ---------------------------------------------------------------------------------------------
_STOP_WORDS = {"and", "the", "with", "for", "experience", "years", "year", "using", "knowledge", "strong",
               "good", "ability", "skills", "skill", "working", "work", "least", "plus", "of", "in"}


def _demo_report(resume_text: str, job_snapshot: dict) -> dict:
    sentences = [s.strip() for s in re.split(r"[\n.;•]", resume_text) if len(s.strip()) > 15]
    findings, skills = [], []
    for requirement in job_snapshot["requirements"]:
        words = [w for w in re.findall(r"[a-z+#]{3,}", requirement["text"].lower()) if w not in _STOP_WORDS]
        hits = [s for s in sentences if any(w in s.lower() for w in words)]
        status = "met" if len(hits) >= 2 else "partially_met" if hits else "unclear"
        evidence = [h[:300] for h in hits[:2]]
        findings.append({
            "requirement_id": requirement["id"], "requirement": requirement["text"],
            "is_essential": requirement["is_essential"], "status": status, "evidence": evidence,
            "reasoning": "Demo mode: based on simple text overlap, not an AI assessment.",
        })
        if hits:
            skills.append({"skill": requirement["text"][:80], "category": "technical", "evidence": evidence[:1]})
    met = sum(1 for f in findings if f["status"] == "met")
    return {
        "summary": f"DEMO MODE (no AI model configured). {met} of {len(findings)} requirements show direct evidence.",
        "relevant_skills": skills,
        "relevant_experience": [],
        "projects": [],
        "achievements": [],
        "transferable_skills": [],
        "requirement_findings": findings,
        "strengths": [f["requirement"] for f in findings if f["status"] == "met"][:5],
        "concerns": [f"No clear evidence for: {f['requirement']}" for f in findings if f["status"] == "unclear"][:5],
        "confidence": "low",
        "uncertainty_notes": ["Generated in demo mode without an AI model. Configure Azure for real screening."],
        "overall_assessment": "Demo assessment only. Review the resume directly.",
    }
