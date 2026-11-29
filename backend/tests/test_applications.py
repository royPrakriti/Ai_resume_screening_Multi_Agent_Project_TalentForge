from conftest import apply, auth, create_job, make_pdf, register


def test_apply_with_docx_and_pdf(client, recruiter_token, candidate_token):
    job = create_job(client, recruiter_token)
    job2 = create_job(client, recruiter_token, title="Second job")
    response = apply(client, candidate_token, job["id"])
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["stage"] == "under_review"   # candidates never see internal statuses
    assert "status" not in body

    response = apply(client, candidate_token, job2["id"], make_pdf(), "cv.pdf")
    assert response.status_code == 201
    assert client.get("/api/applications/mine", headers=auth(candidate_token)).json()["total"] == 2


def test_duplicate_and_closed_job(client, recruiter_token, candidate_token):
    job = create_job(client, recruiter_token)
    assert apply(client, candidate_token, job["id"]).status_code == 201
    duplicate = apply(client, candidate_token, job["id"])
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "APPLICATION_ALREADY_EXISTS"

    client.post(f"/api/jobs/{job['id']}/close", headers=auth(recruiter_token))
    other = register(client, "bob@test.com")
    assert apply(client, other, job["id"]).json()["error"]["code"] == "JOB_CLOSED"


def test_invalid_resume_upload(client, recruiter_token, candidate_token):
    job = create_job(client, recruiter_token)
    response = apply(client, candidate_token, job["id"], b"MZ fake exe", "cv.pdf")
    assert response.status_code == 415
    assert client.get("/api/applications/mine", headers=auth(candidate_token)).json()["total"] == 0


def test_candidates_see_only_their_own_records(client, recruiter_token, candidate_token):
    job = create_job(client, recruiter_token)
    application_id = apply(client, candidate_token, job["id"]).json()["id"]
    other = register(client, "bob@test.com")

    assert client.get(f"/api/applications/mine/{application_id}", headers=auth(other)).status_code == 404
    assert client.get(f"/api/applications/{application_id}/resume", headers=auth(other)).status_code == 404

    own = client.get(f"/api/applications/{application_id}/resume", headers=auth(candidate_token))
    assert own.status_code == 200 and own.content.startswith(b"PK")  # the DOCX file
    recruiter = client.get(f"/api/applications/{application_id}/resume", headers=auth(recruiter_token))
    assert recruiter.status_code == 200
    # Resumes are never publicly accessible
    assert client.get(f"/api/applications/{application_id}/resume").status_code == 401


def test_recruiter_list_and_detail(client, recruiter_token, candidate_token):
    job = create_job(client, recruiter_token)
    application_id = apply(client, candidate_token, job["id"]).json()["id"]
    listing = client.get("/api/applications", headers=auth(recruiter_token)).json()
    assert listing["total"] == 1
    assert listing["items"][0]["status"] == "submitted"
    detail = client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()
    assert detail["pending_step"] == "screening"
    assert detail["resume"]["original_filename"] == "cv.docx"
