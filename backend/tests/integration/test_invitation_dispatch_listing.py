"""SCH-01 permission/filter/pagination boundaries for coordinator dispatch discovery."""

from uuid import uuid4

import pytest
from test_invitation_dispatch import enqueue  # noqa: F401
from test_invitation_dispatch import setup as setup

pytestmark = pytest.mark.integration


def url(db, registration=None, suffix=""):
    return db.base.rstrip("/") + f"?registration_id={registration or db.reg}" + suffix


def test_list_filters_registration_before_pagination_and_projects_only_safe_fields(setup):
    db = setup
    assert enqueue(db).status_code == 200
    response = db.client.get(url(db, suffix="&limit=1"), headers=db.staff)
    assert response.status_code == 200, response.text
    assert response.json()["has_more"] is False
    row = response.json()["items"][0]
    assert row["id"] == str(db.dispatch_id) and row["status"] == "pending"
    assert "lease_token" not in row and "email" not in row and "payload" not in row
    assert db.recipient.hex + "@example.test" not in response.text
    assert db.client.get(url(db, suffix="&offset=1&limit=1"), headers=db.staff).json()["items"] == []
    other = db.journey[6][1]["id"]
    assert db.client.get(url(db, other), headers=db.staff).json()["items"] == []
    assert db.client.get(url(db, uuid4()), headers=db.staff).status_code == 404


@pytest.mark.parametrize("role", ["candidate", "foreign", "anonymous"])
def test_list_denies_non_staff_or_foreign_scope(setup, role):
    db = setup
    headers = {"candidate": db.candidate, "foreign": db.login("admin_b"), "anonymous": {}}[role]
    assert db.client.get(url(db), headers=headers).status_code in {401, 403, 404}


@pytest.mark.parametrize("query", ["&limit=0", "&limit=101", "&offset=-1", "&offset=1000001"])
def test_list_bounds_pages(setup, query):
    db = setup
    assert db.client.get(url(db, suffix=query), headers=db.staff).status_code == 422


def test_list_has_more_and_order_for_two_terminal_bindings(setup):
    db = setup
    assert enqueue(db).status_code == 200
    assert db.mail.run_once() == 1
    second = uuid4()
    response = db.client.put(
        db.recipient_url + "/decisions/" + str(second),
        headers=db.staff,
        json={
            "action": "confirm",
            "expected_revision": 1,
            "email": db.recipient.hex + "@example.test",
            "confirmation_basis": "institution_offline_check",
        },
    )
    assert response.status_code == 200
    new_dispatch = uuid4()
    assert enqueue(db, {**db.body, "confirmation_id": str(second)}, identity=new_dispatch).status_code == 200
    first = db.client.get(url(db, suffix="&limit=1"), headers=db.staff).json()
    following = db.client.get(url(db, suffix="&offset=1&limit=1"), headers=db.staff).json()
    assert first["has_more"] is True and first["items"][0]["id"] == str(new_dispatch)
    assert following["has_more"] is False and following["items"][0]["id"] == str(db.dispatch_id)
