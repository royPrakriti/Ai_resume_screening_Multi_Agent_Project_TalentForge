from conftest import auth, create_job


def test_register_login_and_me(client):
    response = client.post("/api/auth/register",
                           json={"email": "Bob@Test.com", "password": "secret-123", "full_name": "Bob"})
    assert response.status_code == 201
    assert response.json()["role"] == "candidate"
    assert response.json()["email"] == "bob@test.com"  # stored lowercase

    login = client.post("/api/auth/login", json={"email": "bob@test.com", "password": "secret-123"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    assert client.get("/api/auth/me", headers=auth(token)).json()["email"] == "bob@test.com"


def test_duplicate_email_and_wrong_password(client):
    body = {"email": "dup@test.com", "password": "secret-123", "full_name": "Dup"}
    client.post("/api/auth/register", json=body)
    again = client.post("/api/auth/register", json=body)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"

    wrong = client.post("/api/auth/login", json={"email": "dup@test.com", "password": "nope-nope"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_errors_use_standard_format(client):
    response = client.post("/api/auth/register", json={"email": "not-an-email", "password": "x", "full_name": ""})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert isinstance(body["error"]["details"]["errors"], list)


def test_missing_or_bad_token(client):
    assert client.get("/api/auth/me").json()["error"]["code"] == "UNAUTHORIZED"
    assert client.get("/api/auth/me", headers=auth("garbage")).status_code == 401


def test_role_based_access(client, candidate_token, recruiter_token):
    # a candidate cannot create jobs or see recruiter data
    response = client.post("/api/jobs", json={"title": "x"}, headers=auth(candidate_token))
    assert response.status_code == 403
    assert client.get("/api/applications", headers=auth(candidate_token)).status_code == 403
    assert client.get("/api/dashboard/recruiter", headers=auth(candidate_token)).status_code == 403
    # the recruiter cannot use candidate-only endpoints
    assert client.get("/api/candidates/me", headers=auth(recruiter_token)).status_code == 403
    job = create_job(client, recruiter_token)
    assert job["id"] == 1


def test_candidate_profile_update(client, candidate_token):
    response = client.put("/api/candidates/me", json={"headline": "Python developer", "years_experience": 4},
                          headers=auth(candidate_token))
    assert response.status_code == 200
    assert response.json()["headline"] == "Python developer"
    assert client.put("/api/candidates/me", json={"years_experience": 99},
                      headers=auth(candidate_token)).status_code == 422


def test_logged_in_users_cannot_register_accounts(client, recruiter_token, candidate_token):
    body = {"email": "new@test.com", "password": "secret-123", "full_name": "New Person"}
    for token in (recruiter_token, candidate_token):
        response = client.post("/api/auth/register", json=body, headers=auth(token))
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"
    # Not logged in: candidate signs up for themselves
    assert client.post("/api/auth/register", json=body).status_code == 201
