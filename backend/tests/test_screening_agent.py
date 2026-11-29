from app.ai.grounding import ground_report
from conftest import apply, auth, create_job, screen_all

REQUIREMENTS = [
    {"id": "R1", "text": "Python", "is_essential": True},
    {"id": "R2", "text": "Kubernetes", "is_essential": True},
    {"id": "R3", "text": "Team leadership", "is_essential": False},
]
RESUME = "Four years building Python services.\nLed a team of three engineers on a payments project."


def _report(findings):
    return {"summary": "", "relevant_skills": [{"skill": "Python", "category": "technical",
                                                "evidence": ["building Python services", "invented quote"]}],
            "relevant_experience": [], "projects": [], "achievements": [], "transferable_skills": [],
            "requirement_findings": findings, "strengths": [], "concerns": [], "confidence": "medium",
            "uncertainty_notes": [], "overall_assessment": ""}


def test_invented_quotes_are_removed():
    report = ground_report(_report([]), RESUME, REQUIREMENTS)
    assert report["relevant_skills"][0]["evidence"] == ["building Python services"]
    assert report["grounding"]["removed_quotes"] == 1


def test_missing_information_is_unclear_not_missing():
    findings = [
        {"requirement_id": "R1", "requirement": "Python", "is_essential": True, "status": "met",
         "evidence": ["Four years building Python services"], "reasoning": "ok"},
        # AI says "not_met" but has no evidence -> must become "unclear"
        {"requirement_id": "R2", "requirement": "Kubernetes", "is_essential": True, "status": "not_met",
         "evidence": [], "reasoning": "not mentioned"},
        # R3 missing from AI output -> added as unclear
    ]
    report = ground_report(_report(findings), RESUME, REQUIREMENTS)
    by_id = {f["requirement_id"]: f for f in report["requirement_findings"]}
    assert by_id["R1"]["status"] == "met"
    assert by_id["R2"]["status"] == "unclear"
    assert by_id["R3"]["status"] == "unclear"
    assert report["grounding"]["downgraded_findings"] == ["R2"]
    assert report["coverage"]["essential_met"] == 1 and report["coverage"]["essential_unclear"] == 1


def test_met_without_real_evidence_is_downgraded():
    findings = [{"requirement_id": "R1", "requirement": "Python", "is_essential": True, "status": "met",
                 "evidence": ["Ten years at Google"], "reasoning": "prestige"}]
    report = ground_report(_report(findings), RESUME, REQUIREMENTS)
    assert report["requirement_findings"][0]["status"] == "unclear"


def test_python_controls_requirement_list():
    findings = [{"requirement_id": "R9", "requirement": "made up", "is_essential": True, "status": "met",
                 "evidence": [], "reasoning": ""},
                {"requirement_id": "R1", "requirement": "x", "is_essential": False, "status": "met",
                 "evidence": ["Python services"], "reasoning": ""}]
    report = ground_report(_report(findings), RESUME, REQUIREMENTS)
    ids = [f["requirement_id"] for f in report["requirement_findings"]]
    assert ids == ["R1", "R2", "R3"]
    assert report["requirement_findings"][0]["is_essential"] is True  # taken from the job, not the AI


def test_screening_run_saved_with_job_snapshot(client, recruiter_token, candidate_token):
    job = create_job(client, recruiter_token)
    application_id = apply(client, candidate_token, job["id"]).json()["id"]
    screen_all()
    runs = client.get(f"/api/applications/{application_id}/screenings", headers=auth(recruiter_token)).json()
    assert len(runs) == 1 and runs[0]["run_number"] == 1 and runs[0]["status"] == "succeeded"
    run = client.get(f"/api/screenings/{runs[0]['id']}", headers=auth(recruiter_token)).json()
    assert run["model_name"] == "azure:test-deployment"
    assert run["job_snapshot"]["title"] == job["title"]
    assert run["report"]["coverage"]["essential_total"] == 2
    assert run["category"] is not None and run["priority"] is not None
