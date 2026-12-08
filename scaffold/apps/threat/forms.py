"""Flask-WTF forms for the threat modeling module."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    HiddenField,
    IntegerField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
)

from wtforms.validators import DataRequired, Length, NumberRange, Optional, ValidationError

from scaffold.core.i18n import lazy_gettext as _l

from .models import AssetType, MitigationStatus, Methodology, ScenarioStatus, StrideCategory, TreatmentOption


METHODOLOGY_CHOICES = [(m.value, m.value) for m in Methodology]


BIA_CHOICES_PLACEHOLDER: list = []  # populated at runtime in routes

LIKELIHOOD_CHOICES = [
    ("1", "1 – Rare"),
    ("2", "2 – Unlikely"),
    ("3", "3 – Possible"),
    ("4", "4 – Likely"),
    ("5", "5 – Almost certain"),
]

IMPACT_CHOICES = [
    ("1", "1 – Negligible"),
    ("2", "2 – Minor"),
    ("3", "3 – Moderate"),
    ("4", "4 – Significant"),
    ("5", "5 – Critical"),
]

ASSET_TYPE_CHOICES = [(t.value, t.value.replace("_", " ").title()) for t in AssetType]
STRIDE_CHOICES = [
    ("spoofing", "Spoofing (S)"),
    ("tampering", "Tampering (T)"),
    ("repudiation", "Repudiation (R)"),
    ("information_disclosure", "Information Disclosure (I)"),
    ("denial_of_service", "Denial of Service (D)"),
    ("elevation_of_privilege", "Elevation of Privilege (E)"),
    ("lateral_movement", "Lateral Movement (LM)"),
]
TREATMENT_CHOICES = [(t.value, t.value.title()) for t in TreatmentOption]
STATUS_CHOICES = [(s.value, s.value.replace("_", " ").title()) for s in ScenarioStatus]
RESIDUAL_LIKELIHOOD_CHOICES = [("" , "— not set —")] + LIKELIHOOD_CHOICES
RESIDUAL_IMPACT_CHOICES = [("" , "— not set —")] + IMPACT_CHOICES


class ThreatModelForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=255)])
    description = TextAreaField("Description", validators=[Optional()], render_kw={"rows": 3})
    scope = TextAreaField("Scope", validators=[Optional()], render_kw={"rows": 4})
    methodology = SelectField(
        "Methodology",
        validators=[DataRequired()],
        choices=METHODOLOGY_CHOICES,
        default="STRIDE",
        description=_l("threat.model_form.help.methodology"),
    )
    bia_id = SelectField(
        "Import components from BIA",
        validators=[Optional()],
        choices=[],
        coerce=str,
        description=_l("threat.model_form.help.bia_id"),
    )
    submit = SubmitField("Save")


class ThreatModelAssetForm(FlaskForm):
    name = StringField(
        "Name",
        validators=[DataRequired(), Length(max=255)],
        description=_l("threat.asset_form.help.name"),
    )
    asset_type = SelectField(
        "Asset type",
        validators=[DataRequired()],
        choices=ASSET_TYPE_CHOICES,
        description=_l("threat.asset_form.help.asset_type"),
    )
    description = TextAreaField(
        "Description",
        validators=[Optional()],
        render_kw={"rows": 3},
        description=_l("threat.asset_form.help.description"),
    )
    order = IntegerField(
        "Order",
        validators=[Optional(), NumberRange(min=0)],
        default=0,
        description=_l("threat.asset_form.help.order"),
    )
    submit = SubmitField("Save")


class ThreatScenarioForm(FlaskForm):
    stride_category = SelectField(
        "STRIDE-LM category",
        validators=[Optional()],
        choices=STRIDE_CHOICES,
        description=_l("threat.scenario_form.help.stride_category"),
    )
    stride_category_ids = SelectMultipleField(
        "STRIDE-LM categories",
        validators=[Optional()],
        choices=STRIDE_CHOICES,
        description=_l("threat.scenario_form.help.stride_category"),
    )
    asset_id = SelectField(
        "Threatened asset",
        validators=[Optional()],
        choices=[],
        coerce=str,
        description=_l("threat.scenario_form.help.asset_id"),
    )
    asset_ids = SelectMultipleField(
        "Threatened assets",
        validators=[Optional()],
        choices=[],
        description=_l("threat.scenario_form.help.asset_id"),
    )
    title = StringField(
        "Scenario title",
        validators=[DataRequired(), Length(max=255)],
        description=_l("threat.scenario_form.help.title"),
    )
    description = TextAreaField(
        "Description",
        validators=[Optional()],
        render_kw={"rows": 4},
        description=_l("threat.scenario_form.help.description"),
    )
    threat_actor = StringField(
        "Threat actor",
        validators=[Optional(), Length(max=255)],
        description=_l("threat.scenario_form.help.threat_actor"),
    )
    attack_vector = TextAreaField(
        "Attack vector",
        validators=[Optional()],
        render_kw={"rows": 3},
        description=_l("threat.scenario_form.help.attack_vector"),
    )
    preconditions = TextAreaField(
        "Preconditions",
        validators=[Optional()],
        render_kw={"rows": 3},
        description=_l("threat.scenario_form.help.preconditions"),
    )
    impact_description = TextAreaField(
        "Impact description",
        validators=[Optional()],
        render_kw={"rows": 3},
        description=_l("threat.scenario_form.help.impact_description"),
    )
    cia_c = BooleanField("Confidentiality")
    cia_i = BooleanField("Integrity")
    cia_a = BooleanField("Availability")
    # No Optional(): it would skip validate_impact_areas on an empty selection.
    impact_areas = SelectMultipleField(
        _l("threat.scenario_form.label_impact_areas"),
        choices=[],
        render_kw={"size": 5},
        description=_l("threat.scenario_form.help.impact_areas"),
    )
    likelihood = SelectField(
        "Likelihood",
        validators=[DataRequired()],
        choices=LIKELIHOOD_CHOICES,
        default="3",
        description=_l("threat.scenario_form.help.likelihood"),
    )
    impact_score = SelectField(
        "Impact",
        validators=[DataRequired()],
        choices=IMPACT_CHOICES,
        default="3",
        description=_l("threat.scenario_form.help.impact_score"),
    )
    residual_likelihood = SelectField(
        "Residual likelihood",
        validators=[Optional()],
        choices=RESIDUAL_LIKELIHOOD_CHOICES,
        description=_l("threat.scenario_form.help.residual_likelihood"),
    )
    residual_impact = SelectField(
        "Residual impact",
        validators=[Optional()],
        choices=RESIDUAL_IMPACT_CHOICES,
        description=_l("threat.scenario_form.help.residual_impact"),
    )
    treatment = SelectField(
        "Treatment",
        validators=[Optional()],
        choices=[("" , "— select —")] + TREATMENT_CHOICES,
        description=_l("threat.scenario_form.help.treatment"),
    )
    status = SelectField(
        "Status",
        validators=[DataRequired()],
        choices=STATUS_CHOICES,
        description=_l("threat.scenario_form.help.status"),
    )
    owner_id = SelectField(
        "Owner",
        validators=[Optional()],
        choices=[],
        description=_l("threat.scenario_form.help.owner_id"),
    )
    csa_control_ids = SelectMultipleField(
        "Controls selected",
        validators=[Optional()],
        choices=[],
        render_kw={"size": 6},
        description=_l("threat.scenario_form.help.csa_control_ids"),
    )
    library_entry_id = HiddenField(validators=[Optional()])
    methodology = SelectField(
        "Methodology",
        validators=[DataRequired()],
        choices=[
            ("STRIDE", "STRIDE-LM"),
            ("PASTA", "PASTA"),
            ("LINDDUN", "LINDDUN"),
            ("OWASP", "OWASP Top 10"),
        ],
        default="STRIDE",
        description=_l("threat.scenario_form.help.methodology"),
    )
    pasta_stage = SelectField(
        "PASTA stage",
        validators=[Optional()],
        choices=[
            ("", "— not applicable —"),
            ("Asset Analysis", "Asset Analysis"),
            ("Attack Surface Analysis", "Attack Surface Analysis"),
            ("Attack Modeling", "Attack Modeling"),
            ("Threat Analysis", "Threat Analysis"),
            ("Vulnerability Analysis", "Vulnerability Analysis"),
            ("Attack Analysis", "Attack Analysis"),
            ("Impact Analysis", "Impact Analysis"),
        ],
        description=_l("threat.scenario_form.help.pasta_stage"),
    )
    submit = SubmitField("Save scenario")

    def validate_impact_areas(self, field: SelectMultipleField) -> None:
        # Only Mitigate scenarios become a risk (decision 20261208-0640).
        if self.treatment.data == TreatmentOption.MITIGATE.value and not field.data:
            raise ValidationError(_l("threat.scenario_form.impact_areas_required"))


class ThreatLibraryEntryForm(FlaskForm):
    name = StringField(
        "Name",
        validators=[DataRequired(), Length(max=255)],
        description=_l("threat.library.help.name"),
    )
    category = StringField(
        "Category",
        validators=[Optional(), Length(max=100)],
        description=_l("threat.library.help.category"),
    )
    description = TextAreaField(
        "Description",
        validators=[Optional()],
        render_kw={"rows": 4},
    )
    suggested_mitigation = TextAreaField(
        "Suggested mitigation",
        validators=[Optional()],
        render_kw={"rows": 4},
    )
    submit = SubmitField("Save")


class ThreatProductForm(FlaskForm):
    name = StringField(
        "Name",
        validators=[DataRequired(), Length(max=255)],
    )
    description = TextAreaField(
        "Description",
        validators=[Optional()],
        render_kw={"rows": 3},
    )
    owner_id = SelectField(
        "Owner",
        validators=[Optional()],
        choices=[],
    )
    submit = SubmitField("Save")


MITIGATION_STATUS_CHOICES = [(s.value, s.value.replace("_", " ").title()) for s in MitigationStatus]


class ThreatMitigationActionForm(FlaskForm):
    title = StringField(
        "Title",
        validators=[DataRequired(), Length(max=255)],
    )
    description = TextAreaField(
        "Description",
        validators=[Optional()],
        render_kw={"rows": 3},
    )
    status = SelectField(
        "Status",
        validators=[DataRequired()],
        choices=MITIGATION_STATUS_CHOICES,
        default="proposed",
    )
    assigned_to_id = SelectField(
        "Assigned to",
        validators=[Optional()],
        choices=[],
    )
    due_date = DateField(
        "Due date",
        validators=[Optional()],
        format="%Y-%m-%d",
    )
    notes = TextAreaField(
        "Notes",
        validators=[Optional()],
        render_kw={"rows": 2},
    )
    submit = SubmitField("Save")


# ---------------------------------------------------------------------------
# PASTA workflow forms
# ---------------------------------------------------------------------------

from .models import PastaFindingType  # noqa: E402

PASTA_FINDING_TYPE_CHOICES = [
    (t.value, t.value.replace("_", " ").title()) for t in PastaFindingType
]

PRIORITY_CHOICES = [
    ("", "— not set —"),
    ("low", "Low"),
    ("medium", "Medium"),
    ("high", "High"),
    ("critical", "Critical"),
]


class PastaStageForm(FlaskForm):
    """Form for editing a PASTA stage summary and completion notes."""

    summary = TextAreaField(
        "Stage Summary",
        validators=[Optional()],
        render_kw={"rows": 5},
        description=_l("threat.pasta.help.stage_summary"),
    )
    completion_notes = TextAreaField(
        "Completion Notes",
        validators=[Optional()],
        render_kw={"rows": 3},
        description=_l("threat.pasta.help.completion_notes"),
    )
    submit = SubmitField("Save Stage")


class PastaFindingForm(FlaskForm):
    """Form for creating or editing a PASTA finding."""

    finding_type = SelectField(
        "Finding Type",
        validators=[DataRequired()],
        choices=PASTA_FINDING_TYPE_CHOICES,
        description=_l("threat.pasta.help.finding_type"),
    )
    title = StringField(
        "Title",
        validators=[DataRequired(), Length(max=255)],
        description=_l("threat.pasta.help.finding_title"),
    )
    description = TextAreaField(
        "Description",
        validators=[Optional()],
        render_kw={"rows": 4},
        description=_l("threat.pasta.help.finding_description"),
    )
    evidence = TextAreaField(
        "Evidence",
        validators=[Optional()],
        render_kw={"rows": 3},
        description=_l("threat.pasta.help.finding_evidence"),
    )
    priority = SelectField(
        "Priority",
        validators=[Optional()],
        choices=PRIORITY_CHOICES,
        description=_l("threat.pasta.help.finding_priority"),
    )
    asset_ids = SelectMultipleField(
        "Linked Assets",
        validators=[Optional()],
        choices=[],
        description=_l("threat.pasta.help.asset_ids"),
    )
    stride_category_values = SelectMultipleField(
        "STRIDE-LM Mappings (optional)",
        validators=[Optional()],
        choices=STRIDE_CHOICES,
        description=_l("threat.pasta.help.stride_category_values"),
    )
    submit = SubmitField("Save Finding")


# ---------------------------------------------------------------------------
# PASTA risk-conclusion scoring form (T008)
# ---------------------------------------------------------------------------

PASTA_TREATMENT_CHOICES = [
    ("mitigate", "Mitigate"),
    ("accept", "Accept"),
    ("transfer", "Transfer"),
    ("avoid", "Avoid"),
]


class PastaRiskConclusionForm(FlaskForm):
    """Form for recording structured stage-seven likelihood, impact, and treatment."""

    likelihood_score = SelectField(
        "Likelihood",
        validators=[DataRequired()],
        choices=LIKELIHOOD_CHOICES,
        coerce=int,
        description=_l("threat.pasta.risk_conclusion.help.likelihood"),
    )
    impact_score = SelectField(
        "Impact",
        validators=[DataRequired()],
        choices=IMPACT_CHOICES,
        coerce=int,
        description=_l("threat.pasta.risk_conclusion.help.impact"),
    )
    impact_areas = SelectMultipleField(
        _l("threat.scenario_form.label_impact_areas"),
        validators=[DataRequired(message=_l("threat.pasta.risk_conclusion.impact_areas_required"))],
        choices=[],
        render_kw={"size": 5},
        description=_l("threat.pasta.risk_conclusion.help.impact_areas"),
    )
    treatment = SelectField(
        "Treatment",
        validators=[Optional()],
        choices=PASTA_TREATMENT_CHOICES,
        default="mitigate",
        description=_l("threat.pasta.risk_conclusion.help.treatment"),
    )
    publication_notes = TextAreaField(
        "Publication Notes",
        validators=[Optional()],
        render_kw={"rows": 2},
        description=_l("threat.pasta.risk_conclusion.help.publication_notes"),
    )
    submit = SubmitField("Save Scores")
