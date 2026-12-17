import csv
import io
import json
import re
from pathlib import Path

import pytest
from flask import g
from flask_login import login_user
from sqlalchemy import text

from scaffold.apps.bia.models import (
    AvailabilityRequirements,
    BiaTier,
    Component,
    ComponentEnvironment,
    ContextScope,
    RecoveryOption,
    format_duration_seconds,
    parse_duration_seconds,
    recovery_option_key,
)
from scaffold.core.i18n import set_locale
from scaffold.apps.bia.utils import export_to_csv, export_to_sql, import_from_csv, import_from_sql
from scaffold.apps.identity.models import User
from scaffold.models import AuditLog
from scaffold.extensions import db, login_manager


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(14400, "4 h"), (5400, "90 min"), (90, "90 s"), (0, "0 s"), (172800, "2 d"), (None, None)],
)
def test_format_duration_seconds(app, seconds, expected):
    with app.test_request_context():
        assert format_duration_seconds(seconds) == expected


def test_format_duration_seconds_dutch_labels(app):
    with app.test_request_context():
        set_locale("nl")
        assert format_duration_seconds(7200) == "2 u"


def _tier(level, rto=None, rpo=None):
    tier = BiaTier(level=level, name_en=f"T{level}", name_nl=f"T{level}", rto_goal_seconds=rto, rpo_goal_seconds=rpo)
    db.session.add(tier)
    return tier


def _component(context_tier=None, own_tier=None, rto=None, rpo=None):
    context = ContextScope(name="Ctx", tier=context_tier)
    component = Component(name="Comp", context_scope=context, tier=own_tier)
    if rto or rpo:
        component.availability_requirement = AvailabilityRequirements(rto=rto, rpo=rpo)
    db.session.add_all([context, component])
    db.session.commit()
    return component


def test_effective_tier_prefers_own_then_bia_then_none(app):
    own, bia = _tier(1), _tier(2)
    assert _component(context_tier=bia, own_tier=own).effective_tier is own
    assert _component(context_tier=bia).effective_tier is bia
    assert _component().effective_tier is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("45 s", 45),
        ("30 sec", 30),
        ("90 min", 5400),
        ("15 m", 900),
        ("4 h", 14400),
        ("8 hours", 28800),
        ("4 u", 14400),
        ("2 uur", 7200),
        ("1,5 u", 5400),
        ("1.5 h", 5400),
        ("2 d", 172800),
        ("3 dagen", 259200),
        ("1 week", 604800),
        ("2 weken", 1209600),
        ("1 month", 2592000),
        ("1 maand", 2592000),
        ("2 mnd", 5184000),
        ("1 year", 31536000),
        ("1 jaar", 31536000),
        ("Immediate", 0),
        ("0", 0),
        ("none", 0),
        ("-", 0),
        ("1 working day", 86400),
        ("5 Working Days", 432000),
        ("2 business days", 172800),
        ("1 workday", 86400),
        ("1 werkdag", 86400),
        ("2 werkdagen", 172800),
        ("60", None),
        ("next business day", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_duration_seconds(text, expected):
    assert parse_duration_seconds(text) == expected


@pytest.mark.parametrize("text", ["4 h", "240 min", "4 Hours", "4 uur", " 4,0 u "])
def test_recovery_option_key_matches_equal_durations(text):
    assert recovery_option_key("duration", text) == (14400, False)


def test_recovery_option_key_keeps_working_days_apart():
    assert recovery_option_key("duration", "5 days") == (432000, False)
    assert recovery_option_key("duration", "5 working days") == (432000, True)
    assert recovery_option_key("duration", "5 werkdagen") == (432000, True)


@pytest.mark.parametrize(
    "text", [None, "", "-", "none", "0", "immediate", "4 hours during office hours", "2 shifts", "as soon as possible"]
)
def test_recovery_option_key_rejects_incomplete_durations(text):
    assert recovery_option_key("duration", text) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [("99.5%", 99.5), ("99,5", 99.5), ("100 %", 100), ("101%", None), ("Minimal core services", None), ("", None)],
)
def test_recovery_option_key_for_service_levels(text, expected):
    assert recovery_option_key("service_level", text) == expected


def test_effective_recovery_prefers_stored_text_over_tier_goal(app):
    with app.test_request_context():
        component = _component(context_tier=_tier(1, rto=14400, rpo=1800), rto="8 hours", rpo="1 hour")
        assert component.effective_rto == "8 hours"
        assert component.effective_rpo == "1 hour"
        assert component.tier_goal_display("rto") == "4 h"


def test_recovery_source_covers_every_branch(app):
    with app.test_request_context():
        tier = _tier(1, rto=14400, rpo=0)
        assert _component(context_tier=tier).rto_source == "tier"  # goal, nothing stored
        assert _component(context_tier=tier, rto="240 min").rto_source == "tier"  # stored equals goal
        assert _component(context_tier=tier, rto="2 h").rto_source == "manual"  # stored differs
        assert _component(context_tier=tier, rto="next business day").rto_source == "manual"  # unparseable
        day_tier = _tier(2, rto=432000)
        assert _component(context_tier=day_tier, rto="5 days").rto_source == "tier"
        assert _component(context_tier=day_tier, rto="5 working days").rto_source == "manual"
        assert _component(rto="2 h").rto_source == "free_text"  # no goal
        assert _component().rto_source is None  # neither
        assert _component(context_tier=tier, rpo="immediate").rpo_source == "tier"  # 0 s goal
        assert _component(context_tier=tier, rto="   ").rto_source == "tier"  # blank counts as empty


def test_effective_recovery_falls_back_per_field(app):
    with app.test_request_context():
        component = _component(context_tier=_tier(1, rto=14400), rpo="1 hour")
        assert component.effective_rto == "4 h"
        assert component.effective_rpo == "1 hour"


def test_effective_recovery_without_tier_or_text_is_none(app):
    component = _component()
    assert component.effective_rto is None
    assert component.effective_rpo is None


# --- Task 2: tier field on the component routes ---------------------------------
# Local accounts are redirected to MFA enrolment by /auth/login, so the shared
# `login` fixture no longer yields an authenticated client. Set the Flask-Login
# session directly instead.


@pytest.fixture
def logged_in(app, client, active_user, monkeypatch):
    monkeypatch.setattr(login_manager, "session_protection", None)
    token = User.find_by_email("user@example.com").get_id()
    with client.session_transaction() as session:
        session["_user_id"] = token
        session["_fresh"] = True


def _request(client, method, url, **kwargs):
    # Requests reuse the test's app context, and audit listeners fired by the
    # test's own commits cache an anonymous user on `g`; drop it so Flask-Login
    # loads the user from the session.
    g.pop("_login_user", None)
    return getattr(client, method)(url, **kwargs)


def _component_form_data(**overrides):
    data = {"name": "Portal", "info_owner": "", "user_type": "", "description": ""}
    for idx, env in enumerate(("development", "test", "acceptance", "production")):
        data[f"environments-{idx}-environment_type"] = env
        data[f"environments-{idx}-authentication_method"] = ""
    data.update(overrides)
    return data


def _owned_context(tier=None):
    context = ContextScope(name="Owned", author=User.find_by_email("user@example.com"), tier=tier)
    db.session.add(context)
    db.session.commit()
    return context


def test_add_component_saves_tier_or_inherits(app, client, logged_in):
    tier = _tier(1)
    context = _owned_context()
    context_id, tier_id = context.id, tier.id

    with_tier = _request(client, "post", "/bia/add_component", data=_component_form_data(bia_id=str(context_id), tier=str(tier_id)))
    inherit = _request(client, "post", "/bia/add_component", data=_component_form_data(bia_id=str(context_id), name="Other", tier=""))

    assert with_tier.status_code == 200 and inherit.status_code == 200
    assert Component.query.filter_by(name="Portal").one().tier_id == tier_id
    assert Component.query.filter_by(name="Other").one().tier_id is None


def test_edit_component_sets_and_clears_tier(app, client, logged_in):
    tier = _tier(1)
    context = _owned_context(tier=_tier(2))
    component = Component(name="Portal", context_scope=context)
    db.session.add(component)
    db.session.commit()
    component_id, context_id, tier_id = component.id, context.id, tier.id
    url = f"/bia/component/{component_id}/edit"

    assert _request(client, "post", url, data=_component_form_data(bia_id=str(context_id), tier=str(tier_id))).status_code == 302
    assert db.session.get(Component, component_id).tier_id == tier_id

    assert _request(client, "post", url, data=_component_form_data(bia_id=str(context_id), tier="")).status_code == 302
    db.session.expire_all()
    assert db.session.get(Component, component_id).tier_id is None


def test_edit_component_page_labels_inherit_option_with_bia_tier(app, client, logged_in):
    context = _owned_context(tier=_tier(2))
    component = Component(name="Portal", context_scope=context)
    db.session.add(component)
    db.session.commit()

    body = _request(client, "get", f"/bia/component/{component.id}/edit").data.decode()

    assert "Inherit from BIA (TIER 2" in body


def test_get_component_json_reports_effective_tier(app, client, logged_in):
    context = _owned_context(tier=_tier(2))
    inheriting = Component(name="A", context_scope=context)
    own = Component(name="B", context_scope=context, tier=_tier(1))
    db.session.add_all([inheriting, own])
    db.session.commit()

    a = _request(client, "get", f"/bia/get_component/{inheriting.id}").get_json()
    b = _request(client, "get", f"/bia/get_component/{own.id}").get_json()

    assert a["tier"].startswith("TIER 2") and a["tier_inherited"] is True
    assert b["tier"].startswith("TIER 1") and b["tier_inherited"] is False


# --- Availability form: dropdowns with the admin-managed options -------------------

AVAILABILITY_POST = {"mtd": "1 week", "rto": "8 Hours", "rpo": "1 Hour", "masl": "99,5%"}
PAGES = ("/bia/component/{component}/availability", "/bia/item/{context}/availability?component_id={component}")


def _add_options():
    for label in ("1 Hour", "4 Hours", "8 Hours", "5 working days", "1 week"):
        db.session.add(RecoveryOption(kind="duration", label=label))
    for label in ("99,9%", "99,5%"):
        db.session.add(RecoveryOption(kind="service_level", label=label))
    db.session.commit()


def _availability_component(tier=None, options=True, **stored):
    if options:
        _add_options()
    context = _owned_context(tier=tier)
    component = Component(name="Portal", context_scope=context)
    component.availability_requirement = AvailabilityRequirements(**stored)
    db.session.add(component)
    db.session.commit()
    return component.id


def _stored(component_id):
    db.session.expire_all()
    return AvailabilityRequirements.query.filter_by(component_id=component_id).one()


def _url(page, component_id):
    return page.format(component=component_id, context=db.session.get(Component, component_id).context_scope_id)


def _save(client, component_id, page=PAGES[0], **changes):
    data = {**AVAILABILITY_POST, "component_id": component_id, **changes}
    return _request(client, "post", _url(page, component_id), data=data)


def _selected(body, field):
    """The value and label of the selected option."""
    select = re.search(rf'<select[^>]* name="{field}".*?</select>', body, re.S).group(0)
    return re.search(r'<option selected value="([^"]*)">([^<]*)</option>', select).groups()


@pytest.mark.parametrize("page", PAGES)
def test_availability_pages_select_the_tier_and_equivalent_values(app, client, logged_in, page):
    component_id = _availability_component(_tier(1, rto=14400), rpo="60 min", masl="99.5%")

    body = _request(client, "get", _url(page, component_id)).data.decode()

    assert _selected(body, "mtd") == ("", "Not set")
    assert _selected(body, "rto") == ("", "Follow tier (4 h)")
    assert _selected(body, "rpo") == ("1 Hour", "1 Hour")
    assert _selected(body, "masl") == ("99,5%", "99,5%")
    assert "From TIER 1" in body and ": 4 h (inherited from BIA)" in body
    assert "Current value" not in body and "Choose a value" not in body
    assert "Manually configured" not in body


@pytest.mark.parametrize("page", PAGES)
def test_unmatched_stored_value_must_be_replaced(app, client, logged_in, page):
    component_id = _availability_component(mtd="24 hours or so")

    body = _request(client, "get", _url(page, component_id)).data.decode()
    assert _selected(body, "mtd") == ("__choose__", "Choose a value")
    assert "Current value: 24 hours or so." in body
    assert 'aria-describedby="mtd-current"' in body

    response = _save(client, component_id, page, mtd="__choose__")
    body = response.data.decode()
    assert response.status_code == 200
    assert "Choose a value from the list." in body and "Current value: 24 hours or so." in body
    assert 'aria-describedby="mtd-current mtd-error"' in body and 'aria-invalid="true"' in body
    assert _selected(body, "rto") == ("8 Hours", "8 Hours")  # the other choices are kept
    assert (_stored(component_id).mtd, _stored(component_id).rto) == ("24 hours or so", None)

    assert _save(client, component_id, page).status_code == 302
    stored = _stored(component_id)
    assert {name: getattr(stored, name) for name in AVAILABILITY_POST} == AVAILABILITY_POST


@pytest.mark.parametrize("page", PAGES)
def test_value_deleted_while_the_form_was_open_is_rejected(app, client, logged_in, page):
    component_id = _availability_component()

    response = _save(client, component_id, page, rto="2 Hours")

    body = response.data.decode()
    assert response.status_code == 200
    assert "This value is not in the list, or no longer is." in body
    assert _selected(body, "rto") == ("__choose__", "Choose a value")  # not silently "Not set"
    assert _selected(body, "mtd") == ("1 week", "1 week")
    assert _stored(component_id).mtd is None


def test_empty_list_offers_only_the_empty_choice(app, client, logged_in):
    component_id = _availability_component(_tier(1, rto=14400), options=False)

    body = _request(client, "get", _url(PAGES[0], component_id)).data.decode()

    assert re.findall(r"<option[^>]*>([^<]*)<", body) == ["Not set", "Follow tier (4 h)", "Not set", "Not set"]


def test_following_the_tier_or_choosing_its_goal_stores_empty(app, client, logged_in):
    component_id = _availability_component(_tier(1, rto=14400, rpo=3600), rto="2 h")

    assert _save(client, component_id, rto="", rpo="1 Hour").status_code == 302

    stored = _stored(component_id)
    assert (stored.rto, stored.rpo, stored.mtd, stored.masl) == ("", "", "1 week", "99,5%")
    component = db.session.get(Component, component_id)
    assert (component.rto_source, component.effective_rto) == ("tier", "4 h")


def test_deviating_value_is_stored_and_shown_as_manual(app, client, logged_in):
    component_id = _availability_component(_tier(1, rto=14400))

    _save(client, component_id, rto="8 Hours")

    assert _stored(component_id).rto == "8 Hours"
    body = _request(client, "get", _url(PAGES[0], component_id)).data.decode()
    assert _selected(body, "rto") == ("8 Hours", "8 Hours")
    assert body.count("Manually configured; differs from the tier goal") == 1


def test_working_days_equal_to_the_goal_stay_stored(app, client, logged_in):
    component_id = _availability_component(_tier(1, rto=432000))

    _save(client, component_id, rto="5 working days")

    assert _stored(component_id).rto == "5 working days"


def test_update_availability_json_follows_the_same_rules(app, client, logged_in):
    component_id = _availability_component(_tier(1, rto=3600), masl="old masl")
    url = f"/bia/update_availability/{component_id}"

    free_text = _request(client, "post", url, data={**AVAILABILITY_POST, "rto": "60 min"})
    partial = _request(client, "post", url, data={"rto": "1 Hour"})

    assert free_text.status_code == 400 and list(free_text.get_json()["errors"]) == ["rto"]
    assert partial.status_code == 400 and sorted(partial.get_json()["errors"]) == ["masl", "mtd", "rpo"]
    assert _stored(component_id).masl == "old masl"

    response = _request(client, "post", url, data={**AVAILABILITY_POST, "rto": "1 Hour"})
    assert response.get_json() == {"success": True}
    stored = _stored(component_id)
    assert (stored.rto, stored.rpo) == ("", "1 Hour")


# --- Task 4: effective values in views, exports and summary aggregation -----------


def _bia_with_component(bia_name, tier=None, **availability):
    context = ContextScope(name=bia_name, author=User.find_by_email("user@example.com"), tier=tier)
    component = Component(name=f"{bia_name} component", context_scope=context)
    if availability:
        component.availability_requirement = AvailabilityRequirements(**availability)
    db.session.add_all([context, component])
    db.session.commit()
    return context.id


def test_summary_export_uses_tier_goals_and_stored_text(app, client, logged_in, tmp_path, monkeypatch):
    monkeypatch.setattr("scaffold.apps.bia.routes.ensure_export_folder", lambda: tmp_path)
    # Tier goal, and no availability row at all.
    _bia_with_component("Tiered", tier=_tier(1, rto=3600, rpo=900))
    # No tier: stored text is used.
    _bia_with_component("Untiered", rto="2 hours", rpo="45 minutes")

    response = _request(client, "get", "/bia/export_availability_requirements?type=summary")
    body = response.data.decode()

    assert response.status_code == 200
    assert "1 h" in body and "15 min" in body
    assert "2 hours" in body and "45 minutes" in body


def test_summary_export_takes_lowest_effective_value(app, client, logged_in, tmp_path, monkeypatch):
    monkeypatch.setattr("scaffold.apps.bia.routes.ensure_export_folder", lambda: tmp_path)
    context = ContextScope(name="Mixed", author=User.find_by_email("user@example.com"))
    goal_only = Component(name="A", context_scope=context, tier=_tier(1, rto=3600))
    manual = Component(name="B", context_scope=context, tier=_tier(2, rto=600))
    manual.availability_requirement = AvailabilityRequirements(rto="30 minutes")  # overrides its 10 min goal
    db.session.add_all([context, goal_only, manual])
    db.session.commit()

    body = _request(client, "get", "/bia/export_availability_requirements?type=summary").data.decode()

    assert "30 minutes" in body and "10 min" not in body and ">1 h<" not in body


def test_summary_export_shows_equal_masl_values_once(app, client, logged_in, tmp_path, monkeypatch):
    monkeypatch.setattr("scaffold.apps.bia.routes.ensure_export_folder", lambda: tmp_path)
    context = ContextScope(name="Levels", author=User.find_by_email("user@example.com"))
    for name, masl in (("A", "99.9%"), ("B", "99,9%"), ("C", "95%"), ("D", "Core services")):
        component = Component(name=name, context_scope=context)
        component.availability_requirement = AvailabilityRequirements(masl=masl)
    db.session.add(context)
    db.session.commit()

    body = _request(client, "get", "/bia/export_availability_requirements?type=summary").data.decode()

    assert "95%; 99,9%; Core services" in body


def _availability_csv(context):
    exports = export_to_csv(context)
    return next(v for k, v in exports.items() if k.endswith("_availability_requirements.csv"))


def test_availability_csv_lists_every_component_with_source_and_effective_value(app, signed_in):
    tier = _tier(1, rto=14400, rpo=1800)
    context = ContextScope(name="Sources", author=User.find_by_email("user@example.com"))
    follows = Component(name="Follows", context_scope=context, tier=tier)
    manual = Component(name="Manual", context_scope=context, tier=tier)
    manual.availability_requirement = AvailabilityRequirements(rto="2 h", rpo="0,5 uur")
    free = Component(name="Free", context_scope=context)
    free.availability_requirement = AvailabilityRequirements(rto="1 day", mtd="2 days")
    unset = Component(name="Unset", context_scope=context)
    db.session.add_all([context, follows, manual, free, unset])
    db.session.commit()

    rows = list(csv.reader(io.StringIO(_availability_csv(context))))

    assert rows[0][-4:] == ["RTO Source", "Effective RTO", "RPO Source", "Effective RPO"]
    by_name = {row[1]: row for row in rows[1:]}
    assert by_name["Follows"][3:] == ["", "", "", "tier", "4 h", "tier", "30 min"]
    assert by_name["Manual"][3:] == ["2 h", "0,5 uur", "", "manual", "2 h", "tier", "0,5 uur"]
    assert by_name["Free"][2:] == ["2 days", "1 day", "", "", "free text", "1 day", "not set", ""]
    assert by_name["Unset"][6:] == ["not set", "", "not set", ""]


def test_availability_csv_import_skips_rows_without_stored_values(app, signed_in):
    context = ContextScope(name="Import", author=User.find_by_email("user@example.com"))
    follows = Component(name="Follows", context_scope=context, tier=_tier(1, rto=14400))
    manual = Component(name="Manual", context_scope=context)
    manual.availability_requirement = AvailabilityRequirements(rto="2 h")
    db.session.add_all([context, follows, manual])
    db.session.commit()
    files = {**_csv_files(context), "availability_requirements": _availability_csv(context)}

    assert import_from_csv(files) == []  # replaces the BIA with the same name

    db.session.expire_all()
    imported = {c.name: c.availability_requirement for c in Component.query.all()}
    assert imported["Follows"] is None  # tier-only row creates no empty record
    assert imported["Manual"].rto == "2 h"


def test_component_pages_show_tier_goal_without_availability_row(app, client, logged_in):
    context_id = _bia_with_component("Tiered", tier=_tier(1, rto=14400, rpo=1800))

    components_page = _request(client, "get", "/bia/components").data.decode()
    detail_page = _request(client, "get", f"/bia/item/{context_id}").data.decode()

    assert "RTO: 4 h" in components_page and "RPO: 30 min" in components_page
    assert "4 h" in detail_page and "30 min" in detail_page
    assert "manual · tier" not in components_page + detail_page


MANUAL_CHIP = 'bg-amber-500/10 px-2 py-0.5 text-xs text-amber-700 dark:text-amber-200">manual · tier 4 h</span>'


def test_manual_rto_is_marked_in_app_views(app, client, logged_in):
    context_id = _bia_with_component("Manual", tier=_tier(1, rto=14400, rpo=1800), rto="2 h", rpo="30 min")

    pages = {
        "components": "/bia/components",
        "detail": f"/bia/item/{context_id}",
        "requirements": "/bia/requirements",
        "availability": f"/bia/item/{context_id}/availability",
    }
    for name, url in pages.items():
        body = _request(client, "get", url).data.decode()
        assert body.count(MANUAL_CHIP) == 1, name  # RTO deviates; RPO equals its goal
        assert "manual · tier 30 min" not in body, name


def test_manual_rto_is_marked_as_text_in_exports(app, client, logged_in, tmp_path, monkeypatch):
    monkeypatch.setattr("scaffold.apps.bia.routes.ensure_export_folder", lambda: tmp_path)
    context_id = _bia_with_component("Manual", tier=_tier(1, rto=14400), rto="2 h")

    exports = {
        "availability": "/bia/export_availability_requirements",
        "item": f"/bia/item/{context_id}/export",
    }
    for name, url in exports.items():
        body = _request(client, "get", url).data.decode()
        assert "2 h (manual · tier 4 h)" in body, name
        assert MANUAL_CHIP not in body, name


def test_requirements_page_shows_stored_text_over_tier_goal(app, client, logged_in):
    _bia_with_component("Tiered", tier=_tier(1, rto=14400, rpo=1800), rto="stale text")

    body = _request(client, "get", "/bia/requirements").data.decode()

    assert "stale text" in body  # manual override wins
    assert "30 min" in body  # nothing stored for RPO: the tier goal applies


# --- Task 5: incident prefill ------------------------------------------------------


def test_incident_prefill_uses_stored_text_then_tier_goal(app):
    from scaffold.apps.incident.services import get_bia_requirements

    with app.test_request_context():
        manual = _component(context_tier=_tier(1, rto=14400, rpo=1800), rto="stale")
        assert manual.rto_source == "manual"
        assert get_bia_requirements(manual.id) == {"rto": "stale", "rpo": "30 min"}


def test_incident_prefill_is_empty_without_tier_or_text(app):
    from scaffold.apps.incident.services import get_bia_requirements

    assert get_bia_requirements(_component().id) == {"rto": "", "rpo": ""}
    assert get_bia_requirements(9999) == {"rto": "", "rpo": ""}


# --- Task 6: Authentication Overview effective tier -------------------------------


def _overview_row(body, component_name):
    start = body.index(f">{component_name}<")
    return body[start : body.index("</tr>", start)]


def test_authentication_overview_uses_effective_tier(app, client, logged_in, tmp_path, monkeypatch):
    from scaffold.apps.bia.models import AuthenticationMethod, ComponentEnvironment

    monkeypatch.setattr("scaffold.apps.bia.routes.ensure_export_folder", lambda: tmp_path)
    bia_tier, own_tier = _tier(2), _tier(1)
    method = AuthenticationMethod(slug="central-idp", label_en="Central IdP", label_nl="Centraal IdP")
    tiered_bia = ContextScope(name="Tiered BIA", tier=bia_tier)
    untiered_bia = ContextScope(name="Untiered BIA")

    def with_method(component):
        component.environments.append(
            ComponentEnvironment(environment_type="production", is_enabled=True, authentication_method=method)
        )
        return component

    components = [
        # Listed under the authentication method group.
        with_method(Component(name="Grouped Own", context_scope=tiered_bia, tier=own_tier)),
        with_method(Component(name="Grouped Inherit", context_scope=tiered_bia)),
        # Listed among components without an authentication method.
        Component(name="Loose Own", context_scope=tiered_bia, tier=own_tier),
        Component(name="Loose Inherit", context_scope=tiered_bia),
        Component(name="Loose None", context_scope=untiered_bia),
    ]
    db.session.add_all([method, tiered_bia, untiered_bia, *components])
    db.session.commit()

    body = _request(client, "get", "/bia/export_authentication_overview").data.decode()

    assert "TIER 1" in _overview_row(body, "Grouped Own")
    assert "TIER 2" in _overview_row(body, "Grouped Inherit")
    assert "TIER 1" in _overview_row(body, "Loose Own")
    assert "TIER 2" in _overview_row(body, "Loose Inherit")
    loose_none = _overview_row(body, "Loose None")
    assert "TIER" not in loose_none and "Not set" in loose_none


# --- Task 7: export, import, audit and duplicate ----------------------------------


@pytest.fixture
def signed_in(app, active_user, monkeypatch):
    # The identity-sequence sync issues PostgreSQL-only `setval` calls.
    monkeypatch.setattr("scaffold.apps.bia.utils._sync_identity_sequences", lambda: None)
    with app.test_request_context():
        login_user(User.find_by_email("user@example.com"))
        yield


def _tiered_bia():
    """A BIA with component A on its own tier 1 and component B inheriting."""

    tier = _tier(1)
    context = ContextScope(name="Round Trip", author=User.find_by_email("user@example.com"))
    a = Component(name="A", context_scope=context, tier=tier)
    b = Component(name="B", context_scope=context)
    db.session.add_all([context, a, b])
    db.session.commit()
    return context, tier


def _csv_files(context):
    exports = export_to_csv(context)
    return {
        "bia": next(v for k, v in exports.items() if k.endswith("_bia.csv")),
        "components": next(v for k, v in exports.items() if k.endswith("_components.csv")),
    }


def _component_tiers():
    db.session.expire_all()
    return {c.name: c.tier_id for c in Component.query.all()}


def test_csv_round_trip_resolves_component_tier_by_level(app, signed_in):
    context, tier = _tiered_bia()
    files = _csv_files(context)
    assert files["components"].splitlines()[0].endswith("Component Tier")

    # The target environment has the same tier under a different id.
    db.session.execute(text("UPDATE bia_tiers SET id = 7 WHERE level = 1"))
    db.session.commit()
    db.session.expire_all()

    assert import_from_csv(files) == []
    assert _component_tiers() == {"A": 7, "B": None}


def test_csv_import_warns_on_unknown_tier_and_accepts_legacy_files(app, signed_in):
    context, _ = _tiered_bia()
    files = _csv_files(context)

    unknown = dict(files, components=files["components"].replace("TIER 1", "TIER 8"))
    warnings = import_from_csv(unknown)
    assert len(warnings) == 1 and "A" in warnings[0] and "TIER 8" in warnings[0]
    assert _component_tiers() == {"A": None, "B": None}

    rows = [row[:-1] for row in csv.reader(io.StringIO(files["components"]))]
    buffer = io.StringIO()
    csv.writer(buffer).writerows(rows)
    assert import_from_csv(dict(files, components=buffer.getvalue())) == []
    assert _component_tiers() == {"A": None, "B": None}


def test_sql_round_trip_keeps_component_tier(app, signed_in):
    context, tier = _tiered_bia()
    tier_id = tier.id

    assert import_from_sql(export_to_sql(context)) == []
    assert _component_tiers() == {"A": tier_id, "B": None}


def test_sql_import_warns_on_unknown_tier_id(app, signed_in):
    context, _ = _tiered_bia()
    sql = export_to_sql(context)
    db.session.execute(text("DELETE FROM bia_tiers"))
    db.session.commit()

    warnings = import_from_sql(sql)

    assert len(warnings) == 1 and "A" in warnings[0]
    assert _component_tiers() == {"A": None, "B": None}


def test_copy_bia_keeps_component_tiers(app, client, logged_in):
    context, tier = _tiered_bia()
    context_id, tier_id = context.id, tier.id

    assert _request(client, "post", f"/bia/item/{context_id}/copy").status_code in (200, 302)

    copy = ContextScope.query.filter_by(name="Copy of Round Trip").one()
    assert {c.name: c.tier_id for c in copy.components} == {"Copy of A": tier_id, "Copy of B": None}


def test_component_tier_change_is_audited(app):
    context = ContextScope(name="Audited")
    component = Component(name="C", context_scope=context)
    db.session.add_all([context, component])
    db.session.commit()

    component.tier = _tier(1)
    db.session.commit()

    event = AuditLog.query.filter(AuditLog.event_type.like("bia_component.%")).order_by(AuditLog.id.desc()).first()
    assert event is not None
    assert "tier_id" in (event.payload or {}).get("changes", {})


# --- Task 8: context (BIA) tier on import ------------------------------------------


def _context_tier_ids():
    db.session.expire_all()
    return {c.name: c.tier_id for c in ContextScope.query.all()}


def _tiered_and_untiered_bias():
    owner = User.find_by_email("user@example.com")
    tiered = ContextScope(name="Tiered BIA", author=owner, tier=_tier(1))
    untiered = ContextScope(name="Untiered BIA", author=owner)
    db.session.add_all([tiered, untiered])
    db.session.commit()
    return tiered, untiered


def test_csv_import_restores_context_tier_by_level(app, signed_in):
    tiered, untiered = _tiered_and_untiered_bias()
    files = [_csv_files(tiered), _csv_files(untiered)]

    # The target environment has the same tier under a different id.
    db.session.execute(text("UPDATE bia_tiers SET id = 7 WHERE level = 1"))
    db.session.commit()
    db.session.expire_all()

    warnings = [w for f in files for w in import_from_csv(f)]

    assert warnings == []
    assert _context_tier_ids() == {"Tiered BIA": 7, "Untiered BIA": None}


def test_csv_import_warns_on_unknown_context_tier(app, signed_in):
    tiered, _ = _tiered_and_untiered_bias()
    files = _csv_files(tiered)

    warnings = import_from_csv(dict(files, bia=files["bia"].replace("TIER 1", "TIER 8")))

    assert len(warnings) == 1 and "BIA Tiered BIA" in warnings[0]
    assert _context_tier_ids()["Tiered BIA"] is None


def test_sql_import_warns_on_unknown_context_tier_id(app, signed_in):
    tiered, _ = _tiered_and_untiered_bias()
    sql = export_to_sql(tiered)
    db.session.execute(text("DELETE FROM bia_tiers"))
    db.session.commit()

    warnings = import_from_sql(sql)

    assert len(warnings) == 1 and "BIA Tiered BIA" in warnings[0]
    assert _context_tier_ids()["Tiered BIA"] is None


# --- Task 9: access rules, import route warnings and translation parity -----------


def test_user_who_cannot_edit_the_bia_cannot_set_a_component_tier(app, client, logged_in):
    other = User(email="other@example.com")
    other.set_password("Password123!")
    context = ContextScope(name="Not mine", author=other)
    component = Component(name="C", context_scope=context)
    tier = _tier(1)
    db.session.add_all([other, context, component])
    db.session.commit()
    component_id, tier_id = component.id, tier.id

    response = _request(
        client,
        "post",
        f"/bia/update_component/{component_id}",
        data=_component_form_data(tier=str(tier_id)),
    )

    assert response.status_code == 403
    db.session.expire_all()
    assert db.session.get(Component, component_id).tier_id is None


def _flashed(client):
    with client.session_transaction() as session:
        return [message for _category, message in session.get("_flashes", [])]


def test_csv_import_route_flashes_tier_warnings(app, client, logged_in, monkeypatch):
    monkeypatch.setattr("scaffold.apps.bia.utils._sync_identity_sequences", lambda: None)
    files = {
        "bia": ("bia.csv", "BIA Name,BIA Tier\nRoute BIA,TIER 8 > Missing\n"),
        "components": ("components.csv", "Component Name,Gerelateerd aan BIA,Component Tier\nRoute C,Route BIA,TIER 9\n"),
    }
    data = {field: (io.BytesIO(content.encode("utf-8")), name) for field, (name, content) in files.items()}

    response = _request(client, "post", "/bia/import_csv", data=data, content_type="multipart/form-data")

    assert response.status_code == 302
    flashed = _flashed(client)
    assert any("BIA Route BIA" in message and "TIER 8" in message for message in flashed)
    assert any("Component Route C" in message and "TIER 9" in message for message in flashed)


def test_sql_import_route_flashes_tier_warnings(app, client, logged_in, monkeypatch):
    monkeypatch.setattr("scaffold.apps.bia.utils._sync_identity_sequences", lambda: None)
    context = ContextScope(name="SQL Route", author=User.find_by_email("user@example.com"), tier=_tier(1))
    db.session.add_all([context, Component(name="C", context_scope=context)])
    db.session.commit()
    with app.test_request_context():
        sql = export_to_sql(context)
    db.session.execute(text("DELETE FROM bia_tiers"))
    db.session.commit()

    response = _request(
        client,
        "post",
        "/bia/import-sql",
        data={"sql_file": (io.BytesIO(sql.encode("utf-8")), "export.sql")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    flashed = _flashed(client)
    assert any("BIA SQL Route" in message for message in flashed)


TIERING_TRANSLATION_KEYS = (
    "bia.duration.units.s",
    "bia.duration.units.min",
    "bia.duration.units.h",
    "bia.duration.units.d",
    "bia.availability.tier_goal",
    "bia.availability.manual_override",
    "bia.availability.manual_marker",
    "bia.components.labels.tier",
    "bia.components.tooltips.tier",
    "bia.components.tier.inherit",
    "bia.components.tier.inherit_with",
    "bia.components.tier.inherited_suffix",
    "bia.components.table.tier",
    "bia.flash.import_tier_unknown",
    "bia.flash.import_context_tier_unknown",
    *(
        f"bia.export.component_inventory.columns.{column}"
        for column in ("bia", "component", "information", "owner", "authentication", "tier", "tier_source", "authorization")
    ),
    "bia.export.component_inventory.tier_source_component",
    "bia.export.component_inventory.tier_source_bia",
    "bia.export.component_inventory.not_set",
    "bia.export.component_inventory.title",
    "bia.export.component_inventory.empty",
    "bia.dashboard.sidebar.export_component_inventory",
)


def _catalog_value(catalog, dotted_key):
    node = catalog
    for part in dotted_key.split("."):
        node = node[part]
    return node


def test_tiering_translation_keys_exist_in_both_locales_with_matching_placeholders():
    root = Path(__file__).resolve().parents[1] / "scaffold" / "translations"
    catalogs = {lang: json.loads((root / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("en", "nl")}

    for key in TIERING_TRANSLATION_KEYS:
        values = {lang: _catalog_value(catalog, key) for lang, catalog in catalogs.items()}
        assert all(isinstance(v, str) and v.strip() for v in values.values()), key
        placeholders = {lang: set(re.findall(r"{(\w+)}", value)) for lang, value in values.items()}
        assert placeholders["en"] == placeholders["nl"], key


# --- Component inventory export ---------------------------------------------------


def _component_inventory_rows(client, fmt="csv"):
    response = _request(client, "get", f"/bia/export_component_inventory?format={fmt}")
    assert response.status_code == 200
    data = response.data
    response.close()
    assert data.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def test_component_inventory_csv_has_tier_tier_source_and_authorisation(app, client, logged_in):
    bia_tier, own_tier = _tier(1), _tier(2)
    tiered = ContextScope(name="Inventory BIA", tier=bia_tier, technical_administrator="Ops Team")
    own = Component(name="Own Tier", context_scope=tiered, tier=own_tier, info_owner="Alice")
    own.environments.append(
        ComponentEnvironment(environment_type="production", is_enabled=True, used_for_authorization=True)
    )
    inherited = Component(name="Inherited Tier", context_scope=tiered, info_type="   ")
    untiered = ContextScope(name="Another BIA")
    no_tier = Component(name="=cmd()", context_scope=untiered)
    archived = ContextScope(name="Archived BIA", is_archived=True)
    hidden = Component(name="Hidden", context_scope=archived)
    db.session.add_all([tiered, own, inherited, untiered, no_tier, archived, hidden])
    db.session.commit()

    rows = _component_inventory_rows(client)

    assert rows[0] == [
        "BIA", "Component", "Information", "Owner", "Authentication", "Tier", "Tier source", "Authorisation",
    ]
    assert "Ops Team" not in {value for row in rows for value in row}
    # Sorted by BIA, then component; archived BIAs are excluded.
    assert [row[:2] for row in rows[1:]] == [
        ["Another BIA", "'=cmd()"],
        ["Inventory BIA", "Inherited Tier"],
        ["Inventory BIA", "Own Tier"],
    ]
    no_tier_row, inherited_row, own_row = rows[1:]
    assert no_tier_row[2:] == ["Not set", "Not set", "Not set", "Not set", "", "No"]
    assert inherited_row[2] == "Not set"
    assert inherited_row[5].startswith("TIER 1 > ")
    assert inherited_row[6:] == ["BIA", "No"]
    assert own_row[3] == "Alice"
    assert own_row[5].startswith("TIER 2 > ")
    assert own_row[6:] == ["Component", "Yes"]


def test_component_inventory_csv_without_components_has_only_headers(app, client, logged_in):
    assert len(_component_inventory_rows(client)) == 1


def test_component_inventory_export_is_audit_logged(app, client, logged_in):
    _component_inventory_rows(client)

    event = AuditLog.query.filter_by(event_type="bia.exported").one()
    assert event.target_type == "bia_component_inventory"
    assert event.payload["format"] == "csv"


def test_data_inventory_keeps_its_original_columns(app, client, logged_in):
    response = _request(client, "get", "/bia/export_data_inventory")
    assert response.status_code == 200
    header = response.data.decode("utf-8").splitlines()[0]
    response.close()

    assert header == "BIA,Systeem,Informatie,Eigenaar,Authenticatie,Beheer"


def test_component_inventory_html_shows_columns_and_values(app, client, logged_in):
    tier = _tier(1)
    context = ContextScope(name="Html BIA", tier=tier)
    db.session.add_all([context, Component(name="=Html Comp", context_scope=context)])
    db.session.commit()

    for fmt in ("html", "unknown"):
        response = _request(client, "get", f"/bia/export_component_inventory?format={fmt}")
        assert response.status_code == 200
        assert response.mimetype == "text/html"
        body = response.data.decode()
        response.close()
        assert "Tier source</th>" in body
        assert "Authorisation</th>" in body
        # No CSV formula prefix in HTML.
        assert ">=Html Comp<" in body
        assert "TIER 1 &gt; " in body
        assert ">BIA<" in body


def test_component_inventory_html_without_components_shows_empty_state(app, client, logged_in):
    response = _request(client, "get", "/bia/export_component_inventory")
    body = response.data.decode()
    response.close()

    assert "No components found." in body


def test_component_inventory_pdf_is_sent_and_logged(app, client, logged_in, monkeypatch):
    monkeypatch.setattr("scaffold.apps.bia.routes.html_to_pdf_bytes", lambda html: b"%PDF-fake")

    response = _request(client, "get", "/bia/export_component_inventory?format=pdf")

    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert re.search(r'filename="Component_Inventory_\d{8}_\d{6}\.pdf"', response.headers["Content-Disposition"])
    assert response.data == b"%PDF-fake"
    event = AuditLog.query.filter_by(event_type="bia.exported").one()
    assert event.payload["format"] == "pdf"


def test_home_offers_component_inventory_csv_html_and_pdf(app, client, logged_in):
    body = _request(client, "get", "/").data.decode()

    assert "Component inventory" in body
    assert "/bia/export_component_inventory?format=csv" in body
    assert 'href="/bia/export_component_inventory"' in body
    assert "/bia/export_component_inventory?format=pdf" in body


def test_home_lists_every_global_export_when_logged_in(app, client, logged_in):
    body = _request(client, "get", "/").data.decode()

    for href in (
        "/bia/export_all_consequences",
        "/bia/export_all_consequences?format=pdf",
        "/bia/export_all_consequences?type=summary",
        "/bia/export_all_consequences?type=summary&amp;format=pdf",
        "/bia/export_availability_requirements",
        "/bia/export_availability_requirements?format=pdf",
        "/bia/export_availability_requirements?type=summary",
        "/bia/export_availability_requirements?type=summary&amp;format=pdf",
        "/bia/export_data_inventory",
        "/bia/export_all_dependencies",
        "/bia/export_all_dependencies?format=pdf",
        "/bia/export_all_tiers",
        "/bia/export_all_tiers?format=pdf",
        "/bia/export_authentication_overview",
        "/bia/export_authentication_overview?format=pdf",
    ):
        assert f'href="{href}"' in body


def test_dashboard_keeps_only_per_context_exports(app, client, logged_in):
    context = _owned_context()

    body = _request(client, "get", "/bia/index").data.decode()

    for endpoint in (
        "export_data_inventory",
        "export_component_inventory",
        "export_authentication_overview",
        "export_all_consequences",
        "export_availability_requirements",
        "export_all_dependencies",
        "export_all_tiers",
    ):
        assert f"/bia/{endpoint}" not in body
    assert f"/bia/item/{context.id}/export" in body
    assert f"/bia/bia/{context.id}/export/sql" in body


def test_home_hides_exports_for_anonymous_users(app, client):
    response = _request(client, "get", "/")

    assert response.status_code == 200
    assert "/bia/export_" not in response.data.decode()


# --- Tier column in component overviews -------------------------------------------


def test_components_overview_shows_effective_tier_instead_of_context(app, client, logged_in):
    context = _owned_context(tier=_tier(2))
    db.session.add_all([
        Component(name="Own", context_scope=context, tier=_tier(1)),
        Component(name="Inherited", context_scope=context),
    ])
    db.session.commit()

    body = _request(client, "get", "/bia/components").data.decode()

    assert ">Tier</th>" in body
    assert ">Context</th>" not in body
    assert "TIER 1 &gt;" in body and "TIER 2 &gt;" in body


def test_components_overview_without_any_tier_shows_dash(app, client, logged_in):
    db.session.add(Component(name="Untiered", context_scope=_owned_context()))
    db.session.commit()

    body = _request(client, "get", "/bia/components").data.decode()

    assert "Untiered" in body and "TIER " not in body


def test_bia_detail_and_item_export_show_component_tier(app, client, logged_in):
    context = _owned_context(tier=_tier(2))
    db.session.add(Component(name="Portal", context_scope=context, tier=_tier(1)))
    db.session.commit()
    context_id = context.id

    detail = _request(client, "get", f"/bia/item/{context_id}").data.decode()
    export = _request(client, "get", f"/bia/item/{context_id}/export")
    export_body = export.data.decode()
    export.close()

    for body in (detail, export_body):
        assert ">Tier</th>" in body
        assert "TIER 1 &gt;" in body
