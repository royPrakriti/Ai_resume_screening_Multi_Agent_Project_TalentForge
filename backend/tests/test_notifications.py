from app.database import SessionLocal
from app.services import notification_service
from conftest import auth, register


def test_same_notification_is_never_created_twice(client, candidate_token):
    with SessionLocal() as db:
        user_id = db.execute(__import__("sqlalchemy").text("SELECT id FROM users LIMIT 1")).scalar()
        assert notification_service.notify(db, user_id, "test", "Hello", "World", "test:1") is True
        assert notification_service.notify(db, user_id, "test", "Hello", "World", "test:1") is False
        db.commit()
    assert client.get("/api/notifications", headers=auth(candidate_token)).json()["total"] == 1


def test_read_and_unread_counts(client, candidate_token):
    with SessionLocal() as db:
        for i in range(3):
            notification_service.notify(db, 1, "test", "t", "m", f"k:{i}")
        db.commit()
    assert client.get("/api/notifications/unread-count", headers=auth(candidate_token)).json() == {"unread": 3}
    first = client.get("/api/notifications", headers=auth(candidate_token)).json()["items"][0]
    read = client.post(f"/api/notifications/{first['id']}/read", headers=auth(candidate_token)).json()
    assert read["is_read"] is True
    assert client.post("/api/notifications/read-all", headers=auth(candidate_token)).json() == {"updated": 2}
    assert client.get("/api/notifications?unread_only=true", headers=auth(candidate_token)).json()["total"] == 0


def test_cannot_read_someone_elses_notification(client, candidate_token):
    with SessionLocal() as db:
        notification_service.notify(db, 1, "test", "t", "m", "private:1")
        db.commit()
    other = register(client, "mallory@test.com")
    note_id = client.get("/api/notifications", headers=auth(candidate_token)).json()["items"][0]["id"]
    assert client.post(f"/api/notifications/{note_id}/read", headers=auth(other)).status_code == 404
