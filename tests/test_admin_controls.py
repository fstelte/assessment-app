import pytest

from scaffold.apps.csa.models import Assessment, AssessmentTemplate, Control
from scaffold.apps.identity.models import Role
from scaffold.extensions import db
from scaffold.models.audit import AuditLog


@pytest.fixture
def admin_client(client, login):
    role = Role()
    role.name = "admin"
    login.roles.append(role)
    db.session.commit()
    return client


def _control(name: str, *, assessed: bool = False) -> int:
    control = Control()
    control.domain = name
    control.section = name
    template = AssessmentTemplate()
    template.control = control
    template.name = name
    db.session.add_all([control, template])
    if assessed:
        assessment = Assessment()
        assessment.template = template
        db.session.add(assessment)
    db.session.commit()
    return control.id


def _delete(client, control_id: int) -> str:
    # The form uses a prefix per control: delete-{id}-control_id
    response = client.post(
        f"/admin/controls/{control_id}/delete",
        data={f"delete-{control_id}-control_id": str(control_id)},
    )
    assert response.status_code == 302
    return _flashes(client)


def _delete_bulk(client, *control_ids: int) -> str:
    response = client.post("/admin/controls/delete-bulk", data={"control_ids": list(control_ids)})
    assert response.status_code == 302
    return _flashes(client)


def _flashes(client) -> str:
    db.session.rollback()  # only look at what the request committed
    with client.session_transaction() as sess:
        return "\n".join(message for _category, message in sess.pop("_flashes", []))


def _remaining() -> set[str]:
    return {control.domain for control in Control.query.all()}


def test_single_control_delete_successful(admin_client):
    control_id = _control("Firewall")

    assert "Control Firewall deleted." in _delete(admin_client, control_id)
    assert _remaining() == set()


def test_single_delete_keeps_assessed_control(admin_client):
    control_id = _control("MFA", assessed=True)

    message = _delete(admin_client, control_id)

    assert "Control MFA was not deleted" in message and "Delete those first" in message
    assert _remaining() == {"MFA"}
    assert Assessment.query.count() == 1


def test_bulk_delete_skips_and_names_assessed_controls(admin_client):
    assessed_id = _control("MFA", assessed=True)
    free_id = _control("Firewall")

    message = _delete_bulk(admin_client, assessed_id, free_id)

    assert "1 control(s) deleted." in message
    assert "self-assessments: MFA." in message
    assert _remaining() == {"MFA"}
    event = AuditLog.query.filter_by(event_type="delete_bulk", target_type="control").one()
    assert (event.payload["ids"], event.payload["count"]) == ([free_id], 1)


def test_bulk_delete_with_only_assessed_controls_deletes_nothing(admin_client):
    ids = [_control("MFA", assessed=True), _control("Logging", assessed=True)]

    message = _delete_bulk(admin_client, *ids)

    assert "MFA" in message and "Logging" in message
    assert "deleted." not in message
    assert _remaining() == {"MFA", "Logging"}
    assert AuditLog.query.filter_by(event_type="delete_bulk").count() == 0


@pytest.mark.parametrize("ids", [[], ["x"], [999]], ids=["none-selected", "invalid", "not-found"])
def test_bulk_delete_messages_are_translated(admin_client, ids):
    message = _delete_bulk(admin_client, *ids)

    assert message and "admin.controls" not in message
