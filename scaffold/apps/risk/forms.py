"""WTForms definitions supporting risk management flows."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, HiddenField, IntegerField, SelectField, SelectMultipleField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, URL, ValidationError

from .models import Risk, RiskTreatmentOption
from ...core.i18n import gettext as _, lazy_gettext as _l


class RiskForm(FlaskForm):
    """Create or edit a risk entry."""

    title = StringField("Title", validators=[DataRequired(), Length(max=255)])
    description = TextAreaField("Description", validators=[DataRequired()], render_kw={"rows": 4})
    ticket_url = StringField(
        "Ticket link",
        validators=[
            Optional(),
            URL(message=_("admin.risks.form.invalid_ticket_url")),
            Length(max=500),
        ],
    )
    impact = SelectField("Impact", validators=[DataRequired()], choices=[])
    chance = SelectField("Chance", validators=[DataRequired()], choices=[])
    mitigated = BooleanField(_l("risk.residual.mitigated"), validators=[Optional()])
    residual_impact = SelectField(_l("risk.residual.impact"), validators=[Optional()], choices=[])
    residual_chance = SelectField(_l("risk.residual.chance"), validators=[Optional()], choices=[])
    impact_areas = SelectMultipleField(
        "Impact areas",
        validators=[DataRequired()],
        choices=[],
        render_kw={"size": 6},
        description=_l('risk.help.impact_areas'),
    )
    component_ids = SelectMultipleField(
        "Components",
        validators=[DataRequired()],
        choices=[],
        render_kw={"size": 8},
        description=_l('risk.help.component_ids'),
    )
    treatment = SelectField("Treatment", validators=[DataRequired()], choices=[])
    treatment_plan = TextAreaField("Treatment plan", validators=[Optional()], render_kw={"rows": 3})
    treatment_due_date = DateField("Treatment due date", validators=[Optional()])
    treatment_owner_id = SelectField("Owner", validators=[Optional()], choices=[])
    csa_control_ids = SelectMultipleField(
        "CSA Controls",
        validators=[Optional()],
        choices=[],
        render_kw={"size": 6},
    )
    submit = SubmitField("Save risk")

    # Fields owned by the threat scenario sync for threat-linked risks
    # (decision 20261118-0830, amendment).
    SYNC_MANAGED_FIELDS = (
        "title",
        "description",
        "impact",
        "chance",
        "treatment",
        "mitigated",
        "residual_impact",
        "residual_chance",
        "component_ids",
        "csa_control_ids",
    )
    managed_by_threat = False

    def mark_managed_by_threat(self) -> None:
        """Render sync-owned fields disabled and stop validating them."""

        self.managed_by_threat = True
        for name in self.SYNC_MANAGED_FIELDS:
            field = self[name]
            field.validators = [Optional()]
            field.flags.required = False
            field.render_kw = {**(field.render_kw or {}), "disabled": True}

    def lock_impact_areas(self, risk: Risk) -> None:
        """Show the risk's own areas read-only; posted values are ignored (decision 20261208-0638)."""

        field = self.impact_areas
        field.data = [link.area.value for link in risk.impact_area_links]
        field.validators = [Optional()]
        field.flags.required = False
        field.render_kw = {**(field.render_kw or {}), "disabled": True}

    def validate_component_ids(self, field: SelectMultipleField) -> None:  # type: ignore[override]
        if not field.data and not self.managed_by_threat:
            raise ValidationError(_("admin.risks.errors.invalid_components"))

    def validate(self, extra_validators=None):  # type: ignore[override]
        valid = super().validate(extra_validators=extra_validators)
        if not valid:
            return False
        if self.managed_by_threat:
            return True
        requires_control = self.treatment.data == RiskTreatmentOption.MITIGATE.value
        selected_controls: list[str] = []
        seen: set[str] = set()
        for value in self.csa_control_ids.data or []:
            if not value:
                continue
            if value in seen:
                continue
            seen.add(value)
            selected_controls.append(value)
        self.csa_control_ids.data = selected_controls

        if requires_control and not selected_controls:
            self.csa_control_ids.errors.append(_("admin.risks.form.csa_help"))
            return False
        return True


class RiskThresholdForm(FlaskForm):
    """Update severity threshold bounds."""

    severity = HiddenField(validators=[DataRequired()])
    min_score = IntegerField("Min score", validators=[DataRequired(), NumberRange(min=0)])
    max_score = IntegerField("Max score", validators=[DataRequired(), NumberRange(min=0)])
    submit = SubmitField("Save threshold")

    def validate_max_score(self, field: IntegerField) -> None:  # type: ignore[override]
        if self.min_score.data is None or field.data is None:
            return
        if field.data < self.min_score.data:
            raise ValidationError(_("admin.risks.thresholds.errors.invalid_range"))


class RiskActionForm(FlaskForm):
    """Lightweight form used for close/delete buttons."""

    submit = SubmitField("Confirm")


class RiskApprovalForm(FlaskForm):
    """Owner decision on a risk (decisions 20261118-1046, -1058).

    ``fingerprint`` is the risk's approval_fingerprint() when the page was
    rendered; a mismatch means the risk changed and the decision is refused.
    """

    fingerprint = HiddenField(validators=[DataRequired()])
    comment = TextAreaField(validators=[Optional(), Length(max=2000)])
