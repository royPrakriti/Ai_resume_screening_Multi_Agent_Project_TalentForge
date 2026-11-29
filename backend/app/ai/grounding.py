"""Deterministic checks applied to AI output (CONTRACTS.md sections 5.1 and 5.2).

The AI never has the last word: Python verifies evidence, fixes requirement findings
and enforces consistency rules before anything is saved.
"""

import re

QUOTE_SECTIONS = ("relevant_skills", "relevant_experience", "projects", "achievements", "transferable_skills")
MAX_QUOTE_LENGTH = 300


def normalize(text: str) -> str:
    """Lowercase, unify quote/dash characters and collapse whitespace, so formatting differences don't matter."""
    text = text.lower()
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-").replace("•", " ")
    return re.sub(r"\s+", " ", text).strip()


class _QuoteChecker:
    def __init__(self, resume_text: str):
        self.resume = normalize(resume_text)
        self.verified = 0
        self.removed = 0

    def keep_real(self, quotes: list[str]) -> list[str]:
        kept = []
        for quote in quotes or []:
            clean = normalize(quote)
            if clean and len(quote) <= MAX_QUOTE_LENGTH and clean in self.resume:
                kept.append(quote.strip())
                self.verified += 1
            else:
                self.removed += 1
        return kept


def ground_report(report: dict, resume_text: str, requirements: list[dict]) -> dict:
    """Verify every quote against the resume, fix findings, and add 'grounding' and 'coverage'."""
    checker = _QuoteChecker(resume_text)

    for section in QUOTE_SECTIONS:
        for item in report.get(section, []):
            item["evidence"] = checker.keep_real(item.get("evidence", []))

    # Python is the authority on which requirements exist and which are essential
    ai_findings = {f.get("requirement_id"): f for f in report.get("requirement_findings", [])}
    findings, downgraded = [], []
    for requirement in requirements:
        finding = ai_findings.get(requirement["id"])
        if finding is None:
            finding = {"status": "unclear", "evidence": [],
                       "reasoning": "The analysis did not assess this requirement, so it is treated as unclear."}
        finding = {
            "requirement_id": requirement["id"],
            "requirement": requirement["text"],
            "is_essential": requirement["is_essential"],
            "status": finding.get("status", "unclear"),
            "evidence": checker.keep_real(finding.get("evidence", [])),
            "reasoning": finding.get("reasoning", ""),
        }
        # No evidence left -> we cannot claim met/partially met, and missing information is not proof of absence
        if not finding["evidence"] and finding["status"] in ("met", "partially_met", "not_met"):
            finding["reasoning"] += f" [Changed from '{finding['status']}' to 'unclear': no verifiable resume evidence.]"
            finding["status"] = "unclear"
            downgraded.append(requirement["id"])
        findings.append(finding)
    report["requirement_findings"] = findings

    report["grounding"] = {
        "verified_quotes": checker.verified,
        "removed_quotes": checker.removed,
        "downgraded_findings": downgraded,
    }
    report["coverage"] = coverage(findings)
    return report


def coverage(findings: list[dict]) -> dict:
    essential = [f for f in findings if f["is_essential"]]
    optional = [f for f in findings if not f["is_essential"]]

    def count(items, status):
        return sum(1 for f in items if f["status"] == status)

    return {
        "essential_total": len(essential),
        "essential_met": count(essential, "met"),
        "essential_partially_met": count(essential, "partially_met"),
        "essential_not_met": count(essential, "not_met"),
        "essential_unclear": count(essential, "unclear"),
        "optional_total": len(optional),
        "optional_met": count(optional, "met"),
    }


def check_recommendation(recommendation: dict, report: dict) -> dict:
    """Apply the consistency rules and record every change in 'consistency_adjustments'."""
    adjustments = []
    essential_not_met = [f["requirement_id"] for f in report.get("requirement_findings", [])
                         if f["is_essential"] and f["status"] == "not_met"]
    if recommendation.get("category") == "strong_direct_match" and essential_not_met:
        recommendation["category"] = "strong_potential"
        adjustments.append(
            f"Category changed from strong_direct_match to strong_potential because essential "
            f"requirement(s) {', '.join(essential_not_met)} are not met."
        )
    recommendation["consistency_adjustments"] = adjustments
    return recommendation


# ---------------------------------------------------------------------------------------------
# Tier-1 employer detection (deterministic Python, never AI).
# Used ONLY to order candidates who already have the SAME AI priority (CONTRACTS.md 7.5).
# It never changes the category, the priority or any requirement finding.
# Edit this list to match your organisation's definition of "tier 1".
# ---------------------------------------------------------------------------------------------
TIER1_EMPLOYERS = [
    "Microsoft", "Amazon", "Google", "Apple", "Meta", "Netflix", "IBM", "Oracle", "Adobe", "Salesforce",
    "Infosys", "TCS", "Tata Consultancy Services", "Wipro", "HCLTech", "HCL Technologies", "Tech Mahindra",
    "Accenture", "Deloitte", "PwC", "KPMG", "EY", "Capgemini", "Cognizant", "Flipkart", "Walmart",
    "Goldman Sachs", "JPMorgan", "J.P. Morgan", "McKinsey",
]

# Product names that are NOT employers: "Microsoft Excel", "Google Sheets", "Amazon Web Services" ...
_PRODUCT_WORDS = (r"excel|office|word|powerpoint|teams|azure|sql|power\s*bi|outlook|365|dynamics|access|"
                  r"web\s+services|aws|sheets|docs|analytics|cloud|ads|looker|data\s+studio|workspace")
_YEAR = re.compile(r"\b(19|20)\d{2}\b")


def _employer_pattern(name: str) -> re.Pattern:
    return re.compile(rf"(?<![\w.]){re.escape(name)}(?![\w])(?!\s+(?:{_PRODUCT_WORDS})\b)", re.IGNORECASE)


_PATTERNS = [(name, _employer_pattern(name)) for name in TIER1_EMPLOYERS]


def find_tier1_employers(resume_text: str, report: dict | None = None) -> list[str]:
    """Tier-1 employers in the candidate's job history.

    Looks at (1) organisations the screening report lists under relevant experience and
    (2) resume lines that contain a year, which is where employers appear ("Data Analyst, Microsoft (2021 – Present)").
    A skills line such as "Microsoft Excel, Power BI" has no year and product words, so it is not counted.
    """
    places = [line for line in resume_text.splitlines() if _YEAR.search(line)]
    places += [item.get("organization") or "" for item in (report or {}).get("relevant_experience", [])]
    found = []
    for name, pattern in _PATTERNS:
        if name not in found and any(pattern.search(place) for place in places):
            found.append(name)
    return found
