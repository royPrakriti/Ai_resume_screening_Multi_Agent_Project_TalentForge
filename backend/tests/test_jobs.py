from conftest import JOB, auth, create_job


def test_create_job_assigns_requirement_ids(client, recruiter_token):
    job = create_job(client, recruiter_token)
    assert [r["id"] for r in job["requirements"]] == ["R1", "R2", "R3"]
    assert job["status"] == "open"
    assert job["application_count"] == 0


def test_job_needs_an_essential_requirement(client, recruiter_token):
    body = {**JOB, "requirements": [{"text": "Python", "is_essential": False}]}
    response = client.post("/api/jobs", json=body, headers=auth(recruiter_token))
    assert response.status_code == 422


def test_public_sees_only_open_jobs_and_close(client, recruiter_token, candidate_token):
    job = create_job(client, recruiter_token)
    create_job(client, recruiter_token, title="Data Engineer")
    assert client.get("/api/jobs").json()["total"] == 2

    closed = client.post(f"/api/jobs/{job['id']}/close", headers=auth(recruiter_token))
    assert closed.json()["status"] == "closed"
    assert client.post(f"/api/jobs/{job['id']}/close", headers=auth(recruiter_token)).status_code == 409

    assert client.get("/api/jobs", headers=auth(candidate_token)).json()["total"] == 1
    assert client.get(f"/api/jobs/{job['id']}", headers=auth(candidate_token)).status_code == 404
    assert client.get("/api/jobs?status=closed", headers=auth(recruiter_token)).json()["total"] == 1


def test_update_job(client, recruiter_token):
    job = create_job(client, recruiter_token)
    response = client.patch(f"/api/jobs/{job['id']}", headers=auth(recruiter_token),
                            json={"title": "Senior Backend Developer",
                                  "requirements": [{"text": "Python", "is_essential": True}]})
    assert response.status_code == 200
    assert response.json()["title"] == "Senior Backend Developer"
    assert response.json()["requirements"] == [{"id": "R1", "text": "Python", "is_essential": True}]


def test_search_jobs(client, recruiter_token):
    create_job(client, recruiter_token)
    create_job(client, recruiter_token, title="Frontend React Developer", description="Build user interfaces daily.")
    assert client.get("/api/jobs?search=react").json()["total"] == 1
