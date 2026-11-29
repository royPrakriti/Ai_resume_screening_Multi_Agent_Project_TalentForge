"""Tier-1 employer experience orders candidates with the SAME priority; it never changes the AI result."""

from app.ai.grounding import find_tier1_employers
from conftest import apply, auth, create_job, make_docx, register, screen_all

SKILLS = [
    "Wrote SQL queries to build weekly revenue reports for 40 regional teams using Python backend development.",
    "Designed REST API design guidelines and endpoints for reporting services.",
    "Built PostgreSQL databases reports and dashboards for managers.",
]


def test_employer_detection_ignores_product_names():
    text = "Data Analyst, Microsoft — Hyderabad (2021 – Present)\nSkills: Microsoft Excel, Google Sheets, Power BI"
    assert find_tier1_employers(text) == ["Microsoft"]
    assert find_tier1_employers("Skills: Microsoft Excel, Google Sheets, Amazon Web Services (2020)") == []
    assert find_tier1_employers("Analyst, Sri Lakshmi Distributors (2019 – 2021)") == []


def test_same_priority_tier1_first_and_ai_result_unchanged(client, recruiter_token):
    job = create_job(client, recruiter_token)
    small = ["Kavya Reddy", "Data Analyst, Sri Lakshmi Distributors — Vijayawada (2021 – Present)"] + SKILLS
    big = ["Ananya Rao", "Data Analyst, Microsoft — Hyderabad (2021 – Present)"] + SKILLS
    apply(client, register(client, "kavya@test.com", "Kavya Reddy"), job["id"], make_docx(small))   # applies FIRST
    apply(client, register(client, "ananya@test.com", "Ananya Rao"), job["id"], make_docx(big))     # applies second
    screen_all()

    items = client.get("/api/applications?sort=priority", headers=auth(recruiter_token)).json()["items"]
    by_name = {i["candidate"]["full_name"]: i for i in items}
    # Same evidence -> same AI category and priority
    assert by_name["Kavya Reddy"]["category"] == by_name["Ananya Rao"]["category"]
    assert by_name["Kavya Reddy"]["priority"] == by_name["Ananya Rao"]["priority"]
    # Tier-1 experience is detected and shown, and orders Ananya first despite applying later
    assert by_name["Ananya Rao"]["tier1_employers"] == ["Microsoft"]
    assert by_name["Kavya Reddy"]["tier1_employers"] == []
    assert [i["candidate"]["full_name"] for i in items] == ["Ananya Rao", "Kavya Reddy"]


def test_priority_sort_survives_old_and_odd_recommendation_values(client, recruiter_token, candidate_token):
    """Runs without a tier-1 list, with JSON null, or with a whole JSON-null recommendation must not crash sorting."""
    from sqlalchemy import text

    from app.database import engine

    job = create_job(client, recruiter_token)
    for i, odd in enumerate(["'{\"category\": \"strong_potential\"}'", "'{\"tier1_employers\": null}'",
                             "'{\"tier1_employers\": \"Microsoft\"}'", "'null'"]):
        apply(client, register(client, f"odd{i}@test.com"), job["id"])
    screen_all()
    with engine.begin() as conn:
        for i, odd in enumerate(["'{\"category\": \"strong_potential\"}'", "'{\"tier1_employers\": null}'",
                                 "'{\"tier1_employers\": \"Microsoft\"}'", "'null'"], start=1):
            conn.execute(text(f"UPDATE screening_results SET recommendation = {odd}::jsonb WHERE application_id = {i}"))
    response = client.get("/api/applications?sort=priority", headers=auth(recruiter_token))
    assert response.status_code == 200
    assert all(item["tier1_employers"] == [] for item in response.json()["items"])
