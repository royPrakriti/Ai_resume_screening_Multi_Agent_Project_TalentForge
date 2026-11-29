"""Agent 1: Resume Intelligence and Screening.

Input: extracted resume text + a snapshot of the job. Output: a grounded screening report.
This function never raises: an AI failure becomes status "failed" with an error message.
"""

import logging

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

