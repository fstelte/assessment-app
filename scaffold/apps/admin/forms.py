"""Forms used by the administration interface."""

from __future__ import annotations

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import HiddenField, IntegerField, PasswordField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp, ValidationError

from scaffold.core.i18n import gettext as _, lazy_gettext as _l


def _label(key: str) -> str:
    return _l(key)


def _message(key: str) -> str:
    return _l(key)


class SetPasswordForm(FlaskForm):
    """Let an administrator set a local user's password."""

    current_password = PasswordField(
        _label("admin.user_manage.password.current_password"),
        validators=[Optional()],
        render_kw={"autocomplete": "current-password"},
    )
    new_password = PasswordField(
        _label("admin.user_manage.password.new_password"),
        validators=[DataRequired(message=_message("admin.user_manage.password.required"))],
        render_kw={"autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        _label("admin.user_manage.password.confirm_password"),
        validators=[DataRequired(message=_message("admin.user_manage.password.required"))],
        render_kw={"autocomplete": "new-password"},
    )
    submit = SubmitField(_label("admin.user_manage.password.submit"))

    # Checked here rather than with Length/EqualTo: those %-format lazy messages, which the project's lazy type can't do.
    def validate_new_password(self, field: PasswordField) -> None:
        if len(field.data or "") < 12:
            raise ValidationError(_("admin.user_manage.password.too_short"))
        if field.data != self.confirm_password.data:
            raise ValidationError(_("admin.user_manage.password.mismatch"))


class ControlImportForm(FlaskForm):
    """Upload a JSON payload containing control metadata."""

    data_file = FileField(
        _label("csa.admin.import.fields.data_file.label"),
        validators=[
            FileRequired(message=_message("csa.admin.import.fields.data_file.required")),
            FileAllowed(["json"], message=_message("csa.admin.import.fields.data_file.allowed")),
        ],
    )
    submit = SubmitField(_label("csa.admin.import.submit"))


CSF_FUNCTION_VALUES = ("govern", "identify", "protect", "detect", "respond", "recover")


class ControlCreateForm(FlaskForm):
    """Manually create a control entry from the admin UI."""

    code = StringField(
        _label("admin.controls.manual.code_label"),
        validators=[Length(max=120)],
        render_kw={"placeholder": _l("admin.controls.manual.code_placeholder")},
        description=_l("admin.controls.manual.help.code"),
    )
    name = StringField(
        _label("admin.controls.manual.name_label"),
        validators=[DataRequired(), Length(max=255)],
        render_kw={"placeholder": _l("admin.controls.manual.name_placeholder")},
        description=_l("admin.controls.manual.help.name"),
    )
    description = TextAreaField(
        _label("admin.controls.manual.description_label"),
        validators=[Optional(), Length(max=5000)],
        render_kw={
            "placeholder": _l("admin.controls.manual.description_placeholder"),
            "rows": 4,
        },
    )
    # NIST CSF 2.0 function (decision 20261129-1312); blank = not classified.
    function = SelectField(
        _l("csa.controls.function.label"),
        choices=[
            ("", _l("csa.controls.function.none")),
            *[(value, _l(f"csa.controls.function.{value}")) for value in CSF_FUNCTION_VALUES],
        ],
        default="",
        validators=[Optional()],
        description=_l("csa.controls.function.help"),
    )
    submit = SubmitField(_label("admin.controls.manual.submit"))


class ControlUpdateForm(ControlCreateForm):
    """Update an existing control's metadata."""

    control_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField(_label("admin.controls.manual.update_submit"))


class ControlDeleteForm(FlaskForm):
    """Delete an existing control entry."""

    control_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField(_label("admin.controls.manual.delete_submit"))


class PrincipleImportForm(FlaskForm):
    """Upload a JSON payload containing architecture principles."""

    data_file = FileField(
        _label("admin.principles.import.fields.data_file.label"),
        validators=[
            FileRequired(message=_message("admin.principles.import.fields.data_file.required")),
            FileAllowed(["json"], message=_message("admin.principles.import.fields.data_file.allowed")),
        ],
    )
    submit = SubmitField(_label("admin.principles.import.submit"))


class PrincipleCreateForm(FlaskForm):
    """Manually create an architecture principle from the admin UI."""

    name = StringField(
        _label("admin.principles.manual.name_label"),
        validators=[DataRequired(), Length(max=255)],
        render_kw={"placeholder": _l("admin.principles.manual.name_placeholder")},
        description=_l("admin.principles.manual.help.name"),
    )
    description = TextAreaField(
        _label("admin.principles.manual.description_label"),
        validators=[DataRequired()],
        render_kw={
            "placeholder": _l("admin.principles.manual.description_placeholder"),
            "rows": 4,
        },
    )
    submit = SubmitField(_label("admin.principles.manual.submit"))


class PrincipleUpdateForm(PrincipleCreateForm):
    """Update an existing architecture principle's metadata."""

    principle_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField(_label("admin.principles.manual.update_submit"))


class PrincipleDeleteForm(FlaskForm):
    """Delete an existing architecture principle."""

    principle_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField(_label("admin.principles.manual.delete_submit"))


class AuthenticationMethodForm(FlaskForm):
    """Create or update an authentication method option."""

    slug = StringField(
        "Slug",
        validators=[DataRequired(), Length(max=64), Regexp(r"^[a-z0-9-]+$", message="Use lowercase letters, digits, or hyphens.")],
    )
    submit = SubmitField("Save method")


class AuthenticationMethodToggleForm(FlaskForm):
    """Toggle the active state of an authentication method."""

    method_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField("Toggle active state")


class AuthenticationMethodDeleteForm(FlaskForm):
    """Remove or deactivate an authentication method."""

    method_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField("Delete method")


class BiaTierForm(FlaskForm):
    """Create or update a BIA tier."""

    level = IntegerField(
        _label("admin.bia_tiers.table.level"),
        validators=[DataRequired(), NumberRange(min=0)],
    )
    name_en = StringField(
        _label("admin.bia_tier_form.fields.name_en"),
        validators=[DataRequired(), Length(max=255)],
    )
    name_nl = StringField(
        _label("admin.bia_tier_form.fields.name_nl"),
        validators=[DataRequired(), Length(max=255)],
    )
    rto_goal_seconds = IntegerField(
        _label("admin.bia_tier_form.fields.rto_goal_seconds"),
        validators=[Optional(), NumberRange(min=0)],
    )
    rpo_goal_seconds = IntegerField(
        _label("admin.bia_tier_form.fields.rpo_goal_seconds"),
        validators=[Optional(), NumberRange(min=0)],
    )
    submit = SubmitField(_label("actions.save"))


class InformationLabelForm(FlaskForm):
    """Create or update a sensitivity / information classification label."""

    label_en = StringField(
        _label("admin.information_labels.form.label_en"),
        validators=[DataRequired(), Length(max=255)],
    )
    label_nl = StringField(
        _label("admin.information_labels.form.label_nl"),
        validators=[DataRequired(), Length(max=255)],
    )
    severity = IntegerField(
        _label("admin.information_labels.form.severity"),
        validators=[NumberRange(min=0)],
        default=0,
    )
    submit = SubmitField(_label("admin.information_labels.form.submit"))


class InformationLabelToggleForm(FlaskForm):
    """Toggle the active state of an information label."""

    label_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField("Toggle")


class InformationLabelDeleteForm(FlaskForm):
    """Remove an information label."""

    label_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField("Delete")


class BackupCreateForm(FlaskForm):
    """Trigger an admin-initiated encrypted backup."""

    custom_key = StringField(
        _label("admin.backup.create.custom_key_label"),
        validators=[Optional(), Length(max=512)],
        render_kw={"placeholder": _l("admin.backup.create.custom_key_placeholder"), "autocomplete": "off"},
    )
    submit = SubmitField(_label("admin.backup.create.submit"))


class BackupRestoreForm(FlaskForm):
    """Upload a backup file for restore, with optional encryption key."""

    backup_file = FileField(
        _label("admin.backup.restore.file_label"),
        validators=[
            FileRequired(message=_message("admin.backup.restore.file_required")),
            FileAllowed(
                ["gz", "enc", "db", "sql", "dump"],
                message=_message("admin.backup.restore.file_type"),
            ),
        ],
    )
    encryption_key = PasswordField(
        _label("admin.backup.restore.key_label"),
        validators=[Optional(), Length(max=128)],
        description=_l("admin.backup.restore.key_help"),
    )
    submit = SubmitField(_label("admin.backup.restore.submit"))


class PartialRestoreInspectForm(FlaskForm):
    """Upload a backup file for partial restore inspection."""

    backup_file = FileField(
        _label("admin.backup.partial_restore.entry.file_label"),
        validators=[
            FileRequired(message=_message("admin.backup.partial_restore.entry.file_required")),
            FileAllowed(
                ["gz", "enc"],
                message=_message("admin.backup.partial_restore.entry.file_type"),
            ),
        ],
    )
    encryption_key = PasswordField(
        _label("admin.backup.partial_restore.entry.key_label"),
        validators=[Optional(), Length(max=128)],
        description=_l("admin.backup.partial_restore.entry.key_help"),
    )
    submit = SubmitField(_label("admin.backup.partial_restore.entry.submit"))


class PartialRestoreSelectForm(FlaskForm):
    """Table-selection form submitted to the preview endpoint.

    selected_tables is handled as a multi-value field via request.form.getlist().
    This form only carries CSRF + the hidden inspection_id.
    """

    submit = SubmitField(_label("admin.backup.partial_restore.inspect.submit"))


class PartialRestoreExecuteForm(FlaskForm):
    """Confirmation form that triggers the actual partial restore execution."""

    submit = SubmitField(_label("admin.backup.partial_restore.preview.submit"))


class BiaRecoveryOptionForm(FlaskForm):
    """Add or rename a choice for MTD, RTO and RPO ("duration") or MASL ("service_level")."""

    kind = HiddenField(validators=[DataRequired()])
    label = StringField(
        _l("admin.bia_recovery_options.form.label"),
        validators=[DataRequired(), Length(max=255)],
    )
    submit = SubmitField(_l("admin.bia_recovery_options.form.add"))


class BiaRecoveryOptionDeleteForm(FlaskForm):
    """CSRF-only form for the delete buttons."""


class SSPOptionForm(FlaskForm):
    """Create or update an SSP list option: a law/regulation/policy or a monitoring frequency."""

    kind = HiddenField(validators=[DataRequired()])
    name = StringField(
        _l("admin.ssp_options.form.name"),
        validators=[DataRequired(), Length(max=255)],
    )
    description = TextAreaField(
        _l("admin.ssp_options.form.description"),
        validators=[Optional()],
        render_kw={"rows": 2},
    )
    submit = SubmitField(_l("admin.ssp_options.form.add"))


class SSPOptionActionForm(FlaskForm):
    """CSRF-only form for the toggle and delete buttons on SSP list options."""

    submit = SubmitField()
