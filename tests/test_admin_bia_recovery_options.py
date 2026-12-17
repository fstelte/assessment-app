"""Admin page for the MTD/RTO/RPO and MASL lists (decision 20261217-0840).

Feature 20261217-082705-description-configurable-default (Task 4).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scaffold.apps.bia.models import AvailabilityRequirements, Component, ContextScope, RecoveryOption
from scaffold.apps.identity.models import Role, User, UserStatus
from scaffold.extensions import db
from scaffold.models import AuditLog

URL = "/admin/bia/recovery-options"


def _sign_in(client, *, admin):
    user = User(email="someone@example.com", status=UserStatus.ACTIVE)
    user.set_password("Password123!")
    if admin:
        user.roles.append(Role.query.filter_by(name="admin").first() or Role(name="admin"))
    db.session.add(user)
    db.session.commit()
    with client.session_transaction() as session:
        session["_user_id"] = user.get_id()
        session["_fresh"] = True
        session["login_time"] = datetime.now(UTC).isoformat()


@pytest.fixture
def admin(app, client):
    _sign_in(client, admin=True)
    return client


def _add(kind, label):
    option = RecoveryOption(kind=kind, label=label)
    db.session.add(option)
    db.session.commit()
    return option.id


def _labels(kind="duration"):
    db.session.expire_all()
    return sorted(option.label for option in RecoveryOption.query.filter_by(kind=kind))


def _post(client, url, **data):
    return client.post(url, data=data, follow_redirects=True).get_data(as_text=True)


def _audit_details(event):
    return [entry.payload for entry in AuditLog.query.filter_by(event_type=event)]


def test_non_admin_is_refused(app, client):
    option_id = _add("duration", "1 Hour")
    _sign_in(client, admin=False)

    assert client.get(URL).status_code == 403
    assert client.post(URL, data={"kind": "duration", "label": "2 Hours"}).status_code == 403
    assert client.post(f"{URL}/{option_id}", data={"kind": "duration", "label": "2 Hours"}).status_code == 403
    assert client.post(f"{URL}/{option_id}/delete").status_code == 403
    assert _labels() == ["1 Hour"]


def test_add_to_both_lists_in_order(admin):
    _post(admin, URL, kind="duration", label="1 week")
    _post(admin, URL, kind="duration", label="  2   Hours ")
    _post(admin, URL, kind="service_level", label="95%")
    page = _post(admin, URL, kind="service_level", label="99,5%")

    cells = [f'<td class="px-4 py-2 font-medium">{label}</td>' for label in ("2 Hours", "1 week", "99,5%", "95%")]
    assert [page.index(cell) for cell in cells] == sorted(page.index(cell) for cell in cells)
    assert "do not change values already stored" in page
    assert "admin.bia_recovery_options" not in page  # every text is translated
    assert len(_audit_details("bia_recovery_option_created")) == 4


@pytest.mark.parametrize(
    ("kind", "label", "message"),
    [
        ("duration", "60 minutes", "means the same as"),
        ("duration", "as soon as possible", "Enter a number and a unit"),
        ("duration", "immediate", "Enter a number and a unit"),
        ("service_level", "99.5", "means the same as"),
        ("service_level", "101%", "Enter a percentage"),
    ],
)
def test_unreadable_and_duplicate_values_are_refused(admin, kind, label, message):
    _add("duration", "1 Hour")
    _add("service_level", "99,5%")
    other_id = _add(kind, "8 Hours" if kind == "duration" else "90%")

    before = _labels(kind)
    assert message in _post(admin, URL, kind=kind, label=label)
    assert message in _post(admin, f"{URL}/{other_id}", kind=kind, label=label)
    assert _labels(kind) == before


def test_unknown_list_is_refused(admin):
    assert admin.post(URL, data={"kind": "other", "label": "1 Hour"}).status_code == 400


def test_rename_keeps_the_same_value_possible(admin):
    option_id = _add("duration", "1 Hour")

    _post(admin, f"{URL}/{option_id}", kind="duration", label="1 uur")

    assert _labels() == ["1 uur"]
    (details,) = _audit_details("bia_recovery_option_updated")
    assert "1 uur" in json.dumps(details) and "1 Hour" in json.dumps(details)


def test_delete_asks_for_confirmation_and_keeps_stored_values(admin):
    option_id = _add("duration", "1 Hour")
    component = Component(name="Portal", context_scope=ContextScope(name="BIA"))
    component.availability_requirement = AvailabilityRequirements(mtd="1 Hour")
    db.session.add(component)
    db.session.commit()

    page = admin.get(URL).get_data(as_text=True)
    assert "data-confirm-delete=" in page and "onsubmit" not in page  # the CSP blocks inline handlers

    _post(admin, f"{URL}/{option_id}/delete")

    assert _labels() == []
    assert AvailabilityRequirements.query.one().mtd == "1 Hour"
    assert len(_audit_details("bia_recovery_option_deleted")) == 1


def test_list_changes_reach_both_availability_pages(admin):
    component = Component(name="Portal", context_scope=ContextScope(name="BIA", author=User.query.one()))
    db.session.add(component)
    db.session.commit()
    component_id = component.id
    pages = (f"/bia/component/{component_id}/availability", f"/bia/item/{component.context_scope_id}/availability")
    _post(admin, URL, kind="duration", label="3 Hours")

    for page in pages:
        assert '<option value="3 Hours">3 Hours</option>' in admin.get(page).get_data(as_text=True)
    _post(admin, pages[0], mtd="3 Hours", rto="", rpo="", masl="")
    _post(admin, f"{URL}/{RecoveryOption.query.one().id}/delete")

    for page in pages:
        body = admin.get(page).get_data(as_text=True)
        assert "Current value: 3 Hours." in body and '<option value="3 Hours">' not in body
    db.session.expire_all()
    assert AvailabilityRequirements.query.one().mtd == "3 Hours"


def test_admin_hub_links_to_the_page(admin):
    assert f'href="{URL}"' in admin.get("/admin/users").get_data(as_text=True)


def test_texts_exist_in_both_languages():
    def keys(node, prefix=""):
        if not isinstance(node, dict):
            return {prefix}
        return set().union(*(keys(value, f"{prefix}.{key}") for key, value in node.items()))

    root = Path(__file__).resolve().parents[1] / "scaffold" / "translations"
    en, nl = (
        json.loads((root / name).read_text(encoding="utf-8"))["admin"]["bia_recovery_options"]
        for name in ("en.json", "nl.json")
    )
    assert keys(en) == keys(nl)
