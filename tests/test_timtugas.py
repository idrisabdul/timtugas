from datetime import date
import pytest
from app import create_app
from models import db, User, GroupRoom, Task


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.app_context():
        db.create_all()
        g1 = GroupRoom(name="Kelompok A", invite_code="AAA111")
        g2 = GroupRoom(name="Kelompok B", invite_code="BBB222")
        db.session.add_all([g1, g2])
        db.session.flush()

        u1 = User(name="Idris", email="idris@test.local", group_id=g1.id)
        u1.set_password("secret123")
        u2 = User(name="Budi", email="budi@test.local", group_id=g2.id)
        u2.set_password("secret123")
        db.session.add_all([u1, u2])
        db.session.flush()

        t1 = Task(
            group_id=g1.id,
            title="Tugas A",
            assignee_name="Idris",
            due_date=date(2026, 12, 25),
            status="Belum",
        )
        db.session.add(t1)
        db.session.commit()
        task_id = t1.id

    with app.test_client() as c:
        yield c, task_id


def test_cross_group_access_forbidden(client):
    c, task_id = client
    c.post("/login", data={"email": "budi@test.local", "password": "secret123"})
    res = c.post(f"/tasks/{task_id}/status", data={"status": "Selesai"})
    assert res.status_code == 403


@pytest.mark.xfail(reason="Belum ada validasi whitelist status pada update_task_status")
def test_invalid_status_should_be_rejected(client):
    c, task_id = client
    c.post("/login", data={"email": "idris@test.local", "password": "secret123"})
    res = c.post(f"/tasks/{task_id}/status", data={"status": "Ngawur"}, follow_redirects=True)
    assert b"Status tidak valid" in res.data
