"""Forms for the System Security Plan module."""

from __future__ import annotations

import os
from urllib.parse import urlsplit

from flask_wtf import FlaskForm
from flask_wtf.file import MultipleFileField
from PIL import Image, UnidentifiedImageError
from wtforms import DateField, HiddenField, SelectField, SelectMultipleField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional, StopValidation, ValidationError

from scaffold.core.i18n import gettext as _
from scaffold.core.i18n import lazy_gettext as _l

MAX_ARCHITECTURE_OVERVIEW_BYTES = 10 * 1024 * 1024
MAX_ARCHITECTURE_OVERVIEW_DIMENSION_PX = 8000
ARCHITECTURE_OVERVIEW_EXTENSIONS = ("png", "jpg", "jpeg", "pdf")
_IMAGE_MIME_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg"}


def detect_architecture_overview_mime(stream) -> str | None:
    """Return the real MIME type of an upload (PNG, JPEG or PDF), or None.

    Looks at the bytes, not the browser-supplied type or the filename, and
    rewinds the stream before returning.
    """
    stream.seek(0)
    try:
        if stream.read(5) == b"%PDF-":
            return "application/pdf"
        stream.seek(0)
        try:
            image = Image.open(stream)
            return _IMAGE_MIME_TYPES.get(image.format)
        except (UnidentifiedImageError, OSError):
            return None
    finally:
        stream.seek(0)


_ERRORS = "ssp.architecture_overview.upload.errors."


def _architecture_overview_file_error(file_storage) -> str | None:
    """Return the translation key of the first problem with one uploaded file, or None.

    Checks the extension, the size and then the real content: a PDF header, or
    a genuine PNG/JPEG within the pixel limit, so a renamed file is rejected
    with the specific reason (decision 20261118-1530).
    """
    stream = file_storage.stream
    extension = (file_storage.filename or "").rsplit(".", 1)[-1].lower()
    if extension not in ARCHITECTURE_OVERVIEW_EXTENSIONS:
        return _ERRORS + "invalid_type"

    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)
    if size > MAX_ARCHITECTURE_OVERVIEW_BYTES:
        return _ERRORS + "too_large"

    if extension == "pdf":
        return None if detect_architecture_overview_mime(stream) == "application/pdf" else _ERRORS + "invalid_pdf"

    try:
        image = Image.open(stream)
        image.verify()
        stream.seek(0)
        image = Image.open(stream)
        if image.format not in _IMAGE_MIME_TYPES:
            return _ERRORS + "invalid_image"
        if image.width > MAX_ARCHITECTURE_OVERVIEW_DIMENSION_PX or image.height > MAX_ARCHITECTURE_OVERVIEW_DIMENSION_PX:
            return _ERRORS + "dimensions_too_large"
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return _ERRORS + "invalid_image"
    finally:
        stream.seek(0)
    return None


def _validate_architecture_overview_files(form, field):
    """Validate every selected file and report each failure with its filename.

    WTForms keeps one error per raised ValidationError, so the per-file errors
    are appended to ``field.errors`` directly; ``Field.validate`` fails when
    that list is non-empty (decision 20261119-1827, all or nothing).
    """
    files = field.data or []
    if not files:
        raise StopValidation(_l(_ERRORS + "required"))
    for file_storage in files:
        error_key = _architecture_overview_file_error(file_storage)
        if error_key:
            # The raw browser filename is what the user recognises; flashes are autoescaped (CHK004).
            field.errors.append(
                _(_ERRORS + "file_prefix", filename=(file_storage.filename or "")[:100], error=_(error_key))
            )


EXTERNAL_URL_MAX_LENGTH = 500


def is_external_url(value: str) -> bool:
    """Return True for an absolute http(s) URL, the only kind that is safe to render as a link."""
    try:
        parsed = urlsplit(value)
    except ValueError:  # e.g. "http://["
        return False
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc) and not any(ch.isspace() for ch in value)


def validate_external_url(form, field):
    """Accept only an absolute http(s) URL of at most 500 characters (decision 20261118-1530, CHK016).

    Empty values pass (combine with Optional/DataRequired as needed). Blocks
    ``javascript:`` and other schemes so the link is safe to render.
    """
    value = (field.data or "").strip()
    field.data = value or None
    if not value:
        return
    if len(value) > EXTERNAL_URL_MAX_LENGTH:
        raise ValidationError(_l("ssp.forms.errors.url_too_long"))
    if not is_external_url(value):
        raise ValidationError(_l("ssp.forms.errors.url_invalid"))


class SSPEditForm(FlaskForm):
    """Edit SSP-specific metadata fields."""

    laws_option_ids = SelectMultipleField(
        _l("ssp.forms.laws_regulations"),
        validators=[Optional()],
        choices=[],
        coerce=int,
        description=_l("ssp.forms.help.laws_regulations"),
        render_kw={"size": 8},
    )
    authorization_boundary = TextAreaField(
        _l("ssp.forms.authorization_boundary"),
        validators=[Optional()],
        description=_l("ssp.forms.help.authorization_boundary"),
        render_kw={"rows": 4},
    )
    plan_completion_date = DateField(
        _l("ssp.forms.plan_completion_date"),
        validators=[Optional()],
        description=_l("ssp.forms.help.plan_completion_date"),
        format="%Y-%m-%d",
    )
    plan_approval_date = DateField(
        _l("ssp.forms.plan_approval_date"),
        validators=[Optional()],
        description=_l("ssp.forms.help.plan_approval_date"),
        format="%Y-%m-%d",
    )
    monitoring_kpis_kris = TextAreaField(
        _l("ssp.forms.monitoring_kpis_kris"),
        validators=[Optional()],
        description=_l("ssp.forms.help.monitoring_kpis_kris"),
        render_kw={"rows": 4},
    )
    monitoring_what = TextAreaField(
        _l("ssp.forms.monitoring_what"),
        validators=[Optional()],
        description=_l("ssp.forms.help.monitoring_what"),
        render_kw={"rows": 4},
    )
    monitoring_who = TextAreaField(
        _l("ssp.forms.monitoring_who"),
        validators=[Optional()],
        description=_l("ssp.forms.help.monitoring_who"),
        render_kw={"rows": 3},
    )
    monitoring_frequency_id = SelectField(
        _l("ssp.forms.monitoring_frequency"),
        choices=[],
        coerce=int,
        description=_l("ssp.forms.help.monitoring_frequency"),
    )
    adr_register_url = StringField(
        _l("ssp.forms.adr_register_url"),
        validators=[validate_external_url],
        description=_l("ssp.forms.help.adr_register_url"),
        render_kw={"placeholder": "https://", "inputmode": "url"},
    )
    monitoring_tools = TextAreaField(
        _l("ssp.forms.monitoring_tools"),
        validators=[Optional()],
        description=_l("ssp.forms.help.monitoring_tools"),
        render_kw={"rows": 3},
    )
    submit = SubmitField(_l("ssp.forms.save"))


class SSPInterconnectionForm(FlaskForm):
    """Add or edit a system interconnection entry."""

    system_name = StringField(
        _l("ssp.forms.system_name"),
        validators=[DataRequired(), Length(max=255)],
        description=_l("ssp.forms.help.system_name"),
    )
    owning_organization = StringField(
        _l("ssp.forms.owning_organization"),
        validators=[Optional(), Length(max=255)],
        description=_l("ssp.forms.help.owning_organization"),
    )
    agreement_type = SelectField(
        _l("ssp.forms.agreement_type"),
        choices=[
            ("none", "None"),
            ("mou", "MOU"),
            ("isa", "ISA"),
            ("contract", "Contract"),
            ("informal", "Informal"),
        ],
        description=_l("ssp.forms.help.agreement_type"),
    )
    data_direction = SelectField(
        _l("ssp.forms.data_direction"),
        choices=[
            ("bidirectional", "Bidirectional"),
            ("incoming", "Incoming"),
            ("outgoing", "Outgoing"),
        ],
        description=_l("ssp.forms.help.data_direction"),
    )
    security_contact = StringField(
        _l("ssp.forms.security_contact"),
        validators=[Optional(), Length(max=255)],
        description=_l("ssp.forms.help.security_contact"),
    )
    notes = TextAreaField(
        _l("ssp.forms.notes"),
        validators=[Optional()],
        description=_l("ssp.forms.help.notes"),
        render_kw={"rows": 3},
    )
    submit = SubmitField(_l("ssp.forms.save"))


class SSPControlEntryForm(FlaskForm):
    """Annotate a control implementation entry."""

    implementation_status = SelectField(
        _l("ssp.forms.implementation_status"),
        choices=[
            ("planned", "Planned"),
            ("partially_implemented", "Partially Implemented"),
            ("implemented", "Implemented"),
            ("not_applicable", "Not Applicable"),
        ],
        description=_l("ssp.forms.help.implementation_status"),
    )
    responsible_entity = StringField(
        _l("ssp.forms.responsible_entity"),
        validators=[Optional(), Length(max=255)],
        description=_l("ssp.forms.help.responsible_entity"),
    )
    implementation_statement = TextAreaField(
        _l("ssp.forms.implementation_statement"),
        validators=[Optional()],
        description=_l("ssp.forms.help.implementation_statement"),
        render_kw={"rows": 4},
    )
    submit = SubmitField(_l("ssp.forms.save"))


class POAMItemForm(FlaskForm):
    """Create or edit a POA&M item."""

    weakness_description = TextAreaField(
        _l("ssp.forms.weakness_description"),
        validators=[DataRequired()],
        description=_l("ssp.forms.help.weakness_description"),
        render_kw={"rows": 4},
    )
    resources_required = TextAreaField(
        _l("ssp.forms.resources_required"),
        validators=[Optional()],
        description=_l("ssp.forms.help.resources_required"),
        render_kw={"rows": 3},
    )
    point_of_contact = StringField(
        _l("ssp.forms.point_of_contact"),
        validators=[Optional(), Length(max=255)],
        description=_l("ssp.forms.help.point_of_contact"),
    )
    scheduled_completion = DateField(
        _l("ssp.forms.scheduled_completion"),
        validators=[Optional()],
        description=_l("ssp.forms.help.scheduled_completion"),
        format="%Y-%m-%d",
    )
    estimated_cost = StringField(
        _l("ssp.forms.estimated_cost"),
        validators=[Optional(), Length(max=100)],
        description=_l("ssp.forms.help.estimated_cost"),
    )
    jira_url = StringField(
        _l("ssp.forms.jira_url"),
        validators=[validate_external_url],
        description=_l("ssp.forms.help.jira_url"),
        render_kw={"placeholder": "https://", "inputmode": "url"},
    )
    status = SelectField(
        _l("ssp.forms.status"),
        choices=[
            ("open", "Open"),
            ("in_progress", "In Progress"),
            ("completed", "Completed"),
            ("delayed", "Delayed"),
            ("cancelled", "Cancelled"),
        ],
        description=_l("ssp.forms.help.status"),
    )
    submit = SubmitField(_l("ssp.forms.save"))


# Status choices intentionally exclude "superseded": that state is reachable
# only via the supersede action on another ADR (FR-008), never a direct edit.
_ADR_STATUS_CHOICES = [
    ("proposed", "Proposed"),
    ("accepted", "Accepted"),
    ("rejected", "Rejected"),
    ("deprecated", "Deprecated"),
]


class _ADRContentRule:
    """Either an external link, or both context and decision (decision 20261118-1515, CHK017).

    Shared by the create and update forms so the rule is identical in both.
    """

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators=extra_validators)
        if self.external_url.data:
            return valid
        for field in (self.context, self.decision):
            if not (field.data or "").strip():
                field.errors = list(field.errors) + [_l("ssp.adr.forms.errors.context_or_link")]
                valid = False
        return valid


class ADRCreateForm(_ADRContentRule, FlaskForm):
    """Create an Architecture Decision Record (adr.github.io) on an SSP."""

    title = StringField(_l("ssp.adr.forms.title"), validators=[DataRequired(), Length(max=255)])
    primary_principle_id = SelectField(
        _l("ssp.adr.forms.primary_principle"),
        validators=[DataRequired()],
        choices=[],
        coerce=int,
        description=_l("ssp.adr.forms.help.primary_principle"),
    )
    secondary_principle_ids = SelectMultipleField(
        _l("ssp.adr.forms.secondary_principles"),
        validators=[Optional()],
        choices=[],
        coerce=int,
        render_kw={"size": 6},
        description=_l("ssp.adr.forms.help.secondary_principles"),
    )
    status = SelectField(
        _l("ssp.adr.forms.status"),
        choices=_ADR_STATUS_CHOICES,
        description=_l("ssp.adr.forms.help.status"),
    )
    external_url = StringField(
        _l("ssp.adr.forms.external_url"),
        validators=[validate_external_url],
        description=_l("ssp.adr.forms.help.external_url"),
        render_kw={"placeholder": "https://", "inputmode": "url"},
    )
    context = TextAreaField(_l("ssp.adr.forms.context"), validators=[Optional()], render_kw={"rows": 4})
    decision = TextAreaField(_l("ssp.adr.forms.decision"), validators=[Optional()], render_kw={"rows": 4})
    consequences = TextAreaField(_l("ssp.adr.forms.consequences"), validators=[Optional()], render_kw={"rows": 3})
    supersedes_id = SelectField(
        _l("ssp.adr.forms.supersedes"),
        validators=[Optional()],
        choices=[],
        coerce=int,
        description=_l("ssp.adr.forms.help.supersedes"),
    )
    submit = SubmitField(_l("ssp.adr.forms.submit"))


class ADRUpdateForm(_ADRContentRule, FlaskForm):
    """Update an existing ADR. No primary_principle_id or supersedes_id field:

    the primary principle is immutable after creation (FR-004), and supersession
    is a create-time declaration (FR-008), not a generic update.
    """

    adr_id = HiddenField(validators=[DataRequired()])
    title = StringField(_l("ssp.adr.forms.title"), validators=[DataRequired(), Length(max=255)])
    secondary_principle_ids = SelectMultipleField(
        _l("ssp.adr.forms.secondary_principles"),
        validators=[Optional()],
        choices=[],
        coerce=int,
        render_kw={"size": 6},
        description=_l("ssp.adr.forms.help.secondary_principles"),
    )
    status = SelectField(
        _l("ssp.adr.forms.status"),
        choices=_ADR_STATUS_CHOICES,
        description=_l("ssp.adr.forms.help.status"),
    )
    external_url = StringField(
        _l("ssp.adr.forms.external_url"),
        validators=[validate_external_url],
        description=_l("ssp.adr.forms.help.external_url"),
        render_kw={"placeholder": "https://", "inputmode": "url"},
    )
    context = TextAreaField(_l("ssp.adr.forms.context"), validators=[Optional()], render_kw={"rows": 4})
    decision = TextAreaField(_l("ssp.adr.forms.decision"), validators=[Optional()], render_kw={"rows": 4})
    consequences = TextAreaField(_l("ssp.adr.forms.consequences"), validators=[Optional()], render_kw={"rows": 3})
    submit = SubmitField(_l("ssp.adr.forms.update_submit"))


class POAMMilestoneForm(FlaskForm):
    """Add a milestone to a POA&M item."""

    description = TextAreaField(
        _l("ssp.forms.milestone_description"),
        validators=[DataRequired()],
        render_kw={"rows": 2},
    )
    scheduled_date = DateField(
        _l("ssp.forms.scheduled_date"),
        validators=[Optional()],
        format="%Y-%m-%d",
    )
    completed_date = DateField(
        _l("ssp.forms.completed_date"),
        validators=[Optional()],
        format="%Y-%m-%d",
    )
    submit = SubmitField(_l("ssp.forms.add_milestone_btn"))


class SSPArchitectureOverviewUploadForm(FlaskForm):
    """Upload one or more architecture overview files (PNG, JPEG or PDF) for an SSP."""

    files = MultipleFileField(
        _l("ssp.architecture_overview.upload.field.label"),
        description=_l("ssp.architecture_overview.upload.help"),
        render_kw={"accept": ".png,.jpg,.jpeg,.pdf"},
        validators=[_validate_architecture_overview_files],
    )
    submit = SubmitField(_l("ssp.architecture_overview.upload.submit"))
