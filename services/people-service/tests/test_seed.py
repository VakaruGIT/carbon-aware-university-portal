from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import seed
from app.db import get_engine
from app.models import Student, Teacher


def counts(session: Session) -> tuple[int, int]:
    return (
        session.scalar(select(func.count()).select_from(Student)),
        session.scalar(select(func.count()).select_from(Teacher)),
    )


def test_seed_twice_leaves_the_same_rows(client):
    with Session(get_engine()) as session:
        first = seed.seed(session)
        again = seed.seed(session)
        assert first == {"students": 6, "teachers": 3}
        assert again == {"students": 0, "teachers": 0}
        assert counts(session) == (6, 3)


def test_seed_does_not_overwrite_an_edited_row(client):
    with Session(get_engine()) as session:
        seed.seed(session)
    ana = client.get("/students?group=A1").json()["items"][0]
    client.patch(f"/students/{ana['id']}", json={"group": "Z9"})

    with Session(get_engine()) as session:
        seed.seed(session)

    assert client.get(f"/students/{ana['id']}").json()["group"] == "Z9"
    assert client.get("/students").json()["total"] == 6


def test_seed_data_is_served_by_the_api(client):
    with Session(get_engine()) as session:
        seed.seed(session)

    assert client.get("/students").json()["total"] == 6
    assert client.get("/teachers?department=Physics").json()["total"] == 1
