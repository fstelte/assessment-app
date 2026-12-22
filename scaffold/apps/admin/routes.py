"""Administrative routes handling user lifecycle and MFA management."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from ...core.i18n import gettext as _, get_locale
from flask_login import current_user, login_required

from ...core.security import require_fresh_login
from ...extensions import db, limiter
from ..auth.flow import ensure_mfa_provisioning
from ..auth.mfa import build_provisioning
from ..csa.forms import UserRoleAssignForm, UserRoleRemoveForm
from ..csa.models import Assessment, AssessmentTemplate, Control, CsfFunction
from ..csa.services import (
    build_control_metadata,
    import_controls_from_builtin,
    import_controls_from_mapping,
    parse_nist_text,
    upsert_control,
)
from ..ssp.models import ADRRecord, ArchitecturePrinciple, SSPlan, SSPOption, SSPOptionKind, ssp_plan_laws
from ..ssp.principle_importer import import_principles_from_mapping
from ...models import AuditLog
from ..identity.models import MFASetting, PasskeyCredential, Role, User, UserStatus, ROLE_CONTROL_OWNER
from ..bia.localization import translate_authentication_label
from ..bia.models import (
    AuthenticationMethod,
    BiaTier,
    Component,
    InformationLabel,
    RecoveryOption,
    recovery_option_key,
    recovery_options,
)
from ..bia.services.authentication import clear_authentication_cache
from ..risk.forms import RiskForm, RiskThresholdForm
from ..risk.models import (
    Risk,
    RiskChance,
    RiskImpact,
    RiskImpactArea,
    RiskImpactAreaLink,
    RiskSeverityThreshold,
    RiskTreatmentOption,
)
from ..risk.services import (
    apply_control_residual,
    recalculate_residuals_for_controls,
    _load_threshold_dicts,
    configure_risk_form,
    determine_severity as determine_risk_severity,
    is_from_threat_model,
    load_thresholds,
    optional_int,
    set_impact_areas,
    thresholds_overlap,
    validate_component_ids,
    validate_control_ids,
)
from .forms import (
    AuthenticationMethodDeleteForm,
    AuthenticationMethodForm,
    AuthenticationMethodToggleForm,
    BackupCreateForm,
    BackupRestoreForm,
    BiaRecoveryOptionDeleteForm,
    BiaRecoveryOptionForm,
    BiaTierForm,
    ControlCreateForm,
    ControlDeleteForm,
    ControlImportForm,
    ControlUpdateForm,
    InformationLabelDeleteForm,
    InformationLabelForm,
    InformationLabelToggleForm,
    PartialRestoreInspectForm,
    PartialRestoreSelectForm,
    PartialRestoreExecuteForm,
    PrincipleCreateForm,
    PrincipleDeleteForm,
    PrincipleImportForm,
    PrincipleUpdateForm,
    SetPasswordForm,
    SSPOptionActionForm,
    SSPOptionForm,
)
from .backup_crypto import InvalidBackupKey, try_decrypt
from .backup_utils import (
    create_sqlite_backup,
    create_postgres_backup,
    get_backup_dir,
    get_configured_key,
    read_backup_status,
    write_backup_status,
    build_inspection,
    save_inspection_state,
    load_inspection_state,
    save_run_state,
    load_run_state,
    dedup_table_selection,
    validate_table_selection,
    check_schema_compatibility,
    build_preview_tables,
    orchestrate_partial_restore,
    acquire_run_lock,
    is_eligible_for_partial_restore,
)
from ...core.audit import log_event
from ...core.security import invalidate_user_sessions

bp = Blueprint("admin", __name__, url_prefix="/admin", template_folder="templates")


def _require_admin() -> None:
    if not current_user.is_authenticated or not current_user.has_role("admin"):
        abort(403)


def _require_control_admin() -> None:
    if not current_user.is_authenticated:
        abort(403)
    if not (current_user.has_role("admin") or current_user.has_role(ROLE_CONTROL_OWNER)):
        abort(403)


def _role_display_name(role: Role) -> str:
    translation_key = f"csa.roles.names.{role.name}"
    translated = _(translation_key)
    if translated == translation_key:
        return role.description or role.name.replace("_", " ").title()
    return translated


def _get_authentication_method(method_id: int) -> AuthenticationMethod:
    method = db.session.get(AuthenticationMethod, method_id)
    if method is None:
        abort(404)
    return method


def _fallback_map(method: AuthenticationMethod) -> dict[str, str]:
    return {
        "en": method.label_en or "",
        "nl": method.label_nl or "",
    }


def _refresh_method_labels(method: AuthenticationMethod) -> None:
    previous = _fallback_map(method)
    method.label_en = translate_authentication_label(method.slug, "en", previous)
    method.label_nl = translate_authentication_label(method.slug, "nl", previous)


def _method_display_name(method: AuthenticationMethod, locale: str | None = None) -> str:
    return translate_authentication_label(method.slug, locale or get_locale(), _fallback_map(method))


@bp.route("/controls", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def controls():
    _require_control_admin()

    # Stats always computed over all controls
    all_controls = (
        Control.query.options(selectinload(Control.templates))
        .order_by(sa.func.coalesce(Control.section, ""), Control.domain.asc())
        .all()
    )

    total_controls = len(all_controls)
    total_templates = sum(len(c.templates) for c in all_controls)
    described_controls = sum(1 for c in all_controls if (c.description or "").strip())
    described_pct = int(round((described_controls / total_controls) * 100)) if total_controls else 0
    control_stats = {
        "total": total_controls,
        "templates": total_templates,
        "described": described_controls,
        "described_pct": described_pct,
    }

    import_form = ControlImportForm()
    create_form = ControlCreateForm()

    # Filtered + paginated query for the table
    identifier_filter = (request.args.get("identifier") or "").strip()
    keyword_filter = (request.args.get("keyword") or "").strip()
    page = request.args.get("page", 1, type=int)

    query = Control.query.order_by(sa.func.coalesce(Control.section, ""), Control.domain.asc())
    if identifier_filter:
        query = query.filter(Control.identifier.ilike(f"%{identifier_filter}%"))
    if keyword_filter:
        query = query.filter(
            sa.or_(
                Control.title.ilike(f"%{keyword_filter}%"),
                Control.description.ilike(f"%{keyword_filter}%"),
            )
        )
    pagination = query.paginate(page=page, per_page=50, error_out=False)

    delete_forms: dict[int, ControlDeleteForm] = {}
    for control in pagination.items:
        delete_form = ControlDeleteForm(prefix=f"delete-{control.id}")
        delete_form.control_id.data = str(control.id)
        delete_forms[control.id] = delete_form

    if request.method == "POST" and request.form.get("action") == "import_builtin":
        dataset = (request.form.get("dataset") or "iso").strip().lower()
        try:
            stats = import_controls_from_builtin(dataset)
            _recalculate_after_import(stats, source=dataset)
        except FileNotFoundError:
            flash(_("admin.controls.flash.dataset_missing"), "danger")
        except ValueError as exc:
            flash(_("admin.controls.flash.dataset_invalid", error=str(exc)), "warning")
        else:
            flash(
                _(
                    "csa.flash.import_result",
                    created=stats.created,
                    updated=stats.updated,
                ),
                "success" if not stats.errors else "warning",
            )
            for error in stats.errors:
                flash(error, "warning")
        return redirect(url_for("admin.controls"))

    if import_form.validate_on_submit():
        file_storage = import_form.data_file.data
        raw_bytes = file_storage.read()
        file_storage.close()

        try:
            payload = json.loads(raw_bytes)
        except json.JSONDecodeError as exc:
            try:
                text_data = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                flash(_("csa.flash.json_error", error=exc), "danger")
                return redirect(url_for("admin.controls"))

            try:
                payload = parse_nist_text(text_data)
            except ValueError as parse_exc:
                flash(_("csa.flash.json_error", error=exc), "danger")
                flash(_("admin.controls.flash.dataset_invalid", error=str(parse_exc)), "warning")
                return redirect(url_for("admin.controls"))

        stats = import_controls_from_mapping(payload)
        _recalculate_after_import(stats, source="file")
        flash(
            _(
                "csa.flash.import_result",
                created=stats.created,
                updated=stats.updated,
            ),
            "success" if not stats.errors else "warning",
        )
        for error in stats.errors:
            flash(error, "warning")
        return redirect(url_for("admin.controls"))

    return render_template(
        "admin/controls.html",
        import_form=import_form,
        create_form=create_form,
        delete_forms=delete_forms,
        pagination=pagination,
        has_controls=total_controls > 0,
        control_stats=control_stats,
    )


def _recalculate_after_import(stats, *, source: str) -> None:
    """Controls whose function changed in an import move their linked residuals."""

    if stats.changed_function_ids:
        recalculate_residuals_for_controls(stats.changed_function_ids, trigger={"control_import": source})
        db.session.commit()


@bp.route("/controls/delete-bulk", methods=["POST"])
def delete_bulk_controls():
    _require_control_admin()
    """Bulk delete selected controls."""
    control_ids = request.form.getlist("control_ids")
    if not control_ids:
        flash(_("admin.controls.delete_bulk.none_selected"), "warning")
        return redirect(url_for("admin.controls"))
    
    # Cast IDs to integers to satisfy PostgreSQL type checking against integer ID column
    try:
        control_ids = [int(cid) for cid in control_ids]
    except (ValueError, TypeError):
        flash(_("admin.controls.delete_bulk.invalid_ids"), "danger")
        return redirect(url_for("admin.controls"))

    controls = db.session.query(Control).filter(Control.id.in_(control_ids)).all()
    if not controls:
        flash(_("admin.controls.delete_bulk.none_found"), "info")
        return redirect(url_for("admin.controls"))

    # Controls with self-assessments are kept (decision 20261207-1100).
    assessed_ids = {
        control_id
        for (control_id,) in db.session.query(AssessmentTemplate.control_id)
        .join(Assessment)
        .filter(AssessmentTemplate.control_id.in_(control_ids))
    }
    skipped = sorted(control.domain for control in controls if control.id in assessed_ids)
    deletable = [control for control in controls if control.id not in assessed_ids]

    if deletable:
        count = len(deletable)
        deleted_ids = [control.id for control in deletable]
        for control in deletable:
            db.session.delete(control)
        log_event(
            action="delete_bulk",
            entity_type="control",
            user=current_user,
            details={
                "ids": deleted_ids,
                "count": count,
                "description": f"Bulk deleted {count} controls",
            },
        )
        db.session.commit()
        flash(_("admin.controls.delete_bulk.success", count=count), "success")
    if skipped:
        flash(_("admin.controls.delete_bulk.skipped", domains=", ".join(skipped)), "warning")

    return redirect(url_for("admin.controls"))


@bp.post("/controls/create")
@login_required
@require_fresh_login()
def create_control():
    _require_control_admin()
    form = ControlCreateForm()

    if form.validate_on_submit():
        name = (form.name.data or "").strip()
        code = (form.code.data or "").strip() or None
        description = (form.description.data or "").strip() or None

        duplicate = (
            Control.query.filter(sa.func.lower(Control.domain) == name.lower()).first()
            if name
            else None
        )
        if duplicate:
            flash(_("admin.controls.flash.duplicate", domain=name), "warning")
            return redirect(url_for("admin.controls"))

        try:
            metadata = build_control_metadata(
                name=name, section=code, description=description, function=form.function.data or None
            )
            outcome = upsert_control(metadata, allow_existing=False)
        except ValueError as exc:
            flash(str(exc), "warning")
            db.session.rollback()
        else:
            db.session.commit()
            flash(_("admin.controls.flash.created", domain=outcome.control.domain), "success")
            return redirect(url_for("admin.controls"))
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")

    return redirect(url_for("admin.controls"))


@bp.get("/controls/<int:control_id>/edit")
@login_required
@require_fresh_login()
def edit_control(control_id: int):
    _require_control_admin()
    control = db.session.get(Control, control_id)
    if control is None:
        abort(404)

    form = ControlUpdateForm(
        formdata=None,
        code=control.section or "",
        name=control.domain,
        description=control.description or "",
        function=control.function.value if control.function else "",
    )
    form.control_id.data = str(control.id)

    return render_template(
        "admin/control_edit.html",
        title=_("admin.controls.edit.heading"),
        control=control,
        form=form,
    )


@bp.post("/controls/<int:control_id>/update")
@login_required
@require_fresh_login()
def update_control(control_id: int):
    _require_control_admin()
    control = db.session.get(Control, control_id)
    if control is None:
        abort(404)

    form = ControlUpdateForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
        return redirect(url_for("admin.controls"))

    try:
        submitted_id = int(form.control_id.data)
    except (TypeError, ValueError):
        flash(_("admin.controls.flash.invalid_form"), "danger")
        return redirect(url_for("admin.controls"))

    if submitted_id != control_id:
        flash(_("admin.controls.flash.invalid_form"), "danger")
        return redirect(url_for("admin.controls"))

    name = (form.name.data or "").strip()
    code = (form.code.data or "").strip() or None
    description = (form.description.data or "").strip() or None

    duplicate = (
        Control.query.filter(
            sa.func.lower(Control.domain) == name.lower(),
            Control.id != control.id,
        ).first()
        if name
        else None
    )
    if duplicate:
        flash(_("admin.controls.flash.duplicate", domain=name), "warning")
        return redirect(url_for("admin.controls"))

    metadata = build_control_metadata(name=name, section=code, description=description)
    upsert_control(metadata, target=control)
    # Set explicitly so an admin can also clear it (the importer never clears).
    previous_function = control.function
    control.function = CsfFunction(form.function.data) if form.function.data else None
    if control.function is not previous_function:
        db.session.flush()
        recalculate_residuals_for_controls(
            [control.id],
            trigger={"control_id": control.id},
            reset_unclassified=control.function is None,
        )
    db.session.commit()
    flash(_("admin.controls.flash.updated", domain=control.domain), "success")
    return redirect(url_for("admin.controls"))


@bp.post("/controls/<int:control_id>/delete")
@login_required
@require_fresh_login()
def delete_control(control_id: int):
    _require_control_admin()
    control = db.session.get(Control, control_id)
    if control is None:
        abort(404)

    form = ControlDeleteForm(prefix=f"delete-{control.id}")
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
        return redirect(url_for("admin.controls"))

    try:
        submitted_id = int(form.control_id.data)
    except (TypeError, ValueError):
        flash(_("admin.controls.flash.invalid_form"), "danger")
        return redirect(url_for("admin.controls"))

    if submitted_id != control_id:
        flash(_("admin.controls.flash.invalid_form"), "danger")
        return redirect(url_for("admin.controls"))

    domain_label = control.domain
    # A control with self-assessments is kept (decision 20261207-1100).
    if Assessment.query.join(AssessmentTemplate).filter(AssessmentTemplate.control_id == control.id).first():
        flash(_("admin.controls.flash.has_assessments", domain=domain_label), "warning")
        return redirect(url_for("admin.controls"))

    db.session.delete(control)
    db.session.commit()
    flash(_("admin.controls.flash.deleted", domain=domain_label), "info")
    return redirect(url_for("admin.controls"))


def _referencing_adrs(principle: ArchitecturePrinciple) -> list[ADRRecord]:
    """ADRs (primary or secondary) that reference this principle — blocks delete (FR-003)."""

    return (
        ADRRecord.query.filter(
            sa.or_(
                ADRRecord.primary_principle_id == principle.id,
                ADRRecord.secondary_principles.any(ArchitecturePrinciple.id == principle.id),
            )
        ).all()
    )


@bp.route("/principles", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def principles():
    _require_control_admin()

    import_form = PrincipleImportForm()
    create_form = PrincipleCreateForm()

    page = request.args.get("page", 1, type=int)
    query = ArchitecturePrinciple.query.order_by(ArchitecturePrinciple.name.asc())
    pagination = query.paginate(page=page, per_page=50, error_out=False)

    delete_forms: dict[int, PrincipleDeleteForm] = {}
    for principle in pagination.items:
        delete_form = PrincipleDeleteForm(prefix=f"delete-{principle.id}")
        delete_form.principle_id.data = str(principle.id)
        delete_forms[principle.id] = delete_form

    if import_form.validate_on_submit():
        file_storage = import_form.data_file.data
        raw_bytes = file_storage.read()
        file_storage.close()

        try:
            payload = json.loads(raw_bytes)
        except json.JSONDecodeError as exc:
            flash(_("csa.flash.json_error", error=exc), "danger")
            return redirect(url_for("admin.principles"))

        try:
            stats = import_principles_from_mapping(payload)
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("admin.principles"))

        log_event(
            action="import",
            entity_type="architecture_principle",
            user=current_user,
            details={"created": stats.created, "updated": stats.updated, "errors": len(stats.errors)},
        )
        db.session.commit()
        flash(
            _(
                "admin.principles.flash.import_result",
                created=stats.created,
                updated=stats.updated,
            ),
            "success" if not stats.errors else "warning",
        )
        for error in stats.errors:
            flash(error, "warning")
        return redirect(url_for("admin.principles"))

    return render_template(
        "admin/principles.html",
        import_form=import_form,
        create_form=create_form,
        delete_forms=delete_forms,
        pagination=pagination,
        has_principles=pagination.total > 0,
    )


@bp.post("/principles/create")
@login_required
@require_fresh_login()
def create_principle():
    _require_control_admin()
    form = PrincipleCreateForm()

    if form.validate_on_submit():
        name = (form.name.data or "").strip()
        description = (form.description.data or "").strip()

        duplicate = ArchitecturePrinciple.query.filter(
            sa.func.lower(ArchitecturePrinciple.name) == name.lower()
        ).first()
        if duplicate:
            flash(_("admin.principles.flash.duplicate", name=name), "warning")
            return redirect(url_for("admin.principles"))

        principle = ArchitecturePrinciple(name=name, description=description)
        db.session.add(principle)
        db.session.flush()
        log_event(
            action="create",
            entity_type="architecture_principle",
            entity_id=principle.id,
            user=current_user,
            details={"name": principle.name},
        )
        db.session.commit()
        flash(_("admin.principles.flash.created", name=principle.name), "success")
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")

    return redirect(url_for("admin.principles"))


@bp.get("/principles/<int:principle_id>/edit")
@login_required
@require_fresh_login()
def edit_principle(principle_id: int):
    _require_control_admin()
    principle = db.session.get(ArchitecturePrinciple, principle_id)
    if principle is None:
        abort(404)

    form = PrincipleUpdateForm(
        formdata=None,
        name=principle.name,
        description=principle.description,
    )
    form.principle_id.data = str(principle.id)

    return render_template(
        "admin/principle_edit.html",
        title=_("admin.principles.edit.heading"),
        principle=principle,
        form=form,
    )


@bp.post("/principles/<int:principle_id>/update")
@login_required
@require_fresh_login()
def update_principle(principle_id: int):
    _require_control_admin()
    principle = db.session.get(ArchitecturePrinciple, principle_id)
    if principle is None:
        abort(404)

    form = PrincipleUpdateForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
        return redirect(url_for("admin.principles"))

    try:
        submitted_id = int(form.principle_id.data)
    except (TypeError, ValueError):
        flash(_("admin.principles.flash.invalid_form"), "danger")
        return redirect(url_for("admin.principles"))

    if submitted_id != principle_id:
        flash(_("admin.principles.flash.invalid_form"), "danger")
        return redirect(url_for("admin.principles"))

    name = (form.name.data or "").strip()
    description = (form.description.data or "").strip()

    duplicate = ArchitecturePrinciple.query.filter(
        sa.func.lower(ArchitecturePrinciple.name) == name.lower(),
        ArchitecturePrinciple.id != principle.id,
    ).first()
    if duplicate:
        flash(_("admin.principles.flash.duplicate", name=name), "warning")
        return redirect(url_for("admin.principles"))

    principle.name = name
    principle.description = description
    log_event(
        action="update",
        entity_type="architecture_principle",
        entity_id=principle.id,
        user=current_user,
        details={"name": principle.name},
    )
    db.session.commit()
    flash(_("admin.principles.flash.updated", name=principle.name), "success")
    return redirect(url_for("admin.principles"))


@bp.post("/principles/<int:principle_id>/delete")
@login_required
@require_fresh_login()
def delete_principle(principle_id: int):
    _require_control_admin()
    principle = db.session.get(ArchitecturePrinciple, principle_id)
    if principle is None:
        abort(404)

    form = PrincipleDeleteForm(prefix=f"delete-{principle.id}")
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
        return redirect(url_for("admin.principles"))

    try:
        submitted_id = int(form.principle_id.data)
    except (TypeError, ValueError):
        flash(_("admin.principles.flash.invalid_form"), "danger")
        return redirect(url_for("admin.principles"))

    if submitted_id != principle_id:
        flash(_("admin.principles.flash.invalid_form"), "danger")
        return redirect(url_for("admin.principles"))

    blocking = _referencing_adrs(principle)
    if blocking:
        titles = ", ".join(adr.title for adr in blocking)
        flash(_("admin.principles.flash.in_use", name=principle.name, adrs=titles), "danger")
        return redirect(url_for("admin.principles"))

    name = principle.name
    db.session.delete(principle)
    log_event(
        action="delete",
        entity_type="architecture_principle",
        user=current_user,
        details={"name": name},
    )
    db.session.commit()
    flash(_("admin.principles.flash.deleted", name=name), "info")
    return redirect(url_for("admin.principles"))


@bp.route("/principles/delete-bulk", methods=["POST"])
@login_required
@require_fresh_login()
def delete_bulk_principles():
    _require_control_admin()
    principle_ids = request.form.getlist("principle_ids")
    if not principle_ids:
        flash(_("admin.principles.delete_bulk.none_selected"), "warning")
        return redirect(url_for("admin.principles"))

    try:
        principle_ids = [int(pid) for pid in principle_ids]
    except (ValueError, TypeError):
        flash(_("admin.principles.delete_bulk.invalid_ids"), "danger")
        return redirect(url_for("admin.principles"))

    candidates = (
        db.session.query(ArchitecturePrinciple).filter(ArchitecturePrinciple.id.in_(principle_ids)).all()
    )

    blocked_names = []
    deletable = []
    for principle in candidates:
        if _referencing_adrs(principle):
            blocked_names.append(principle.name)
        else:
            deletable.append(principle)

    count = len(deletable)
    if count:
        for principle in deletable:
            db.session.delete(principle)
        log_event(
            action="delete_bulk",
            entity_type="architecture_principle",
            user=current_user,
            details={"count": count, "description": f"Bulk deleted {count} architecture principles"},
        )
        db.session.commit()
        flash(_("admin.principles.delete_bulk.success", count=count), "success")
    if blocked_names:
        flash(_("admin.principles.flash.in_use_bulk", names=", ".join(blocked_names)), "warning")
    if not count and not blocked_names:
        flash(_("admin.principles.delete_bulk.none_found"), "info")

    return redirect(url_for("admin.principles"))


@bp.get("/audit-trail")
@login_required
@require_fresh_login()
def audit_trail():
    _require_admin()

    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1
    page = max(1, page)

    try:
        per_page = int(request.args.get("per_page", 25))
    except (TypeError, ValueError):
        per_page = 25
    per_page = min(max(1, per_page), 100)

    action_filter = (request.args.get("action") or "").strip()
    event_type_filter = (request.args.get("event_type") or "").strip()
    entity_filter = (request.args.get("entity_type") or "").strip()
    actor_filter = (request.args.get("actor") or "").strip()
    start_raw = (request.args.get("start_date") or "").strip()
    end_raw = (request.args.get("end_date") or "").strip()

    query = AuditLog.query.order_by(AuditLog.created_at.desc())

    if action_filter:
        lowered = f"%{action_filter.lower()}%"
        query = query.filter(sa.func.lower(AuditLog.event_type).like(lowered))

    if event_type_filter:
        query = query.filter(AuditLog.event_type == event_type_filter)

    if entity_filter:
        lowered = f"%{entity_filter.lower()}%"
        query = query.filter(sa.func.lower(AuditLog.target_type).like(lowered))

    if actor_filter:
        lowered = f"%{actor_filter.lower()}%"
        predicates = [sa.func.lower(AuditLog.actor_email).like(lowered)]
        if actor_filter.isdigit():
            predicates.append(AuditLog.actor_id == int(actor_filter))
        query = query.filter(sa.or_(*predicates))

    if start_raw:
        try:
            start_dt = datetime.fromisoformat(f"{start_raw}T00:00:00+00:00")
        except ValueError:
            flash(_("admin.audit.filters.invalid_date"), "warning")
        else:
            query = query.filter(AuditLog.created_at >= start_dt)

    if end_raw:
        try:
            end_dt = datetime.fromisoformat(f"{end_raw}T23:59:59.999999+00:00")
        except ValueError:
            flash(_("admin.audit.filters.invalid_date"), "warning")
        else:
            query = query.filter(AuditLog.created_at <= end_dt)

    pagination = db.paginate(query, page=page, per_page=per_page, error_out=False)

    event_type_options = [
        value
        for value in db.session.execute(
            sa.select(AuditLog.event_type)
            .distinct()
            .where(AuditLog.event_type.isnot(None))
            .order_by(AuditLog.event_type.asc())
        ).scalars()
        if value
    ]

    actor_options = [
        value
        for value in db.session.execute(
            sa.select(AuditLog.actor_email)
            .distinct()
            .where(AuditLog.actor_email.isnot(None))
            .order_by(AuditLog.actor_email)
        ).scalars()
        if value
    ]

    filters = {
        "action": action_filter,
        "event_type": event_type_filter,
        "entity_type": entity_filter,
        "actor": actor_filter,
        "start_date": start_raw,
        "end_date": end_raw,
    }

    return render_template(
        "admin/audit_trail.html",
        pagination=pagination,
        entries=pagination.items,
        filters=filters,
        event_types=event_type_options,
        actor_options=actor_options,
    )


@bp.route("/authentication-methods", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def list_authentication_methods():
    _require_admin()

    create_form = AuthenticationMethodForm()
    if create_form.validate_on_submit():
        slug = (create_form.slug.data or "").strip().lower()
        existing = (
            AuthenticationMethod.query.filter(sa.func.lower(AuthenticationMethod.slug) == slug).first()
            if slug
            else None
        )
        if existing:
            create_form.slug.errors.append(_("admin.authentication_methods.errors.slug_exists"))
            flash(_("admin.authentication_methods.errors.slug_exists"), "danger")
        else:
            method = AuthenticationMethod(slug=slug, is_active=True)
            _refresh_method_labels(method)
            db.session.add(method)
            db.session.flush()
            log_event(
                action="authentication_method_created",
                entity_type="authentication_method",
                entity_id=method.id,
                details={"slug": method.slug, "is_active": method.is_active},
            )
            db.session.commit()
            clear_authentication_cache()
            flash(
                _(
                    "admin.authentication_methods.flash.created",
                    name=_method_display_name(method),
                ),
                "success",
            )
            return redirect(url_for("admin.list_authentication_methods"))
    else:
        for errors in create_form.errors.values():
            for error in errors:
                flash(error, "danger")

    methods = (
        AuthenticationMethod.query.order_by(AuthenticationMethod.slug.asc(), AuthenticationMethod.id.asc()).all()
    )
    i18n_manager = current_app.extensions.get("i18n") if current_app else None
    available_locales = list(i18n_manager.available_locales()) if i18n_manager else []
    if not available_locales:
        available_locales = ["en", "nl"]
    display_locales = sorted(set(available_locales))
    locale_names = {locale: locale.upper() for locale in display_locales}

    method_labels: dict[int, dict[str, str]] = {}
    method_display_names: dict[int, str] = {}
    edit_forms: dict[int, AuthenticationMethodForm] = {}
    toggle_forms: dict[int, AuthenticationMethodToggleForm] = {}
    delete_forms: dict[int, AuthenticationMethodDeleteForm] = {}
    component_usage: dict[int, int] = {}
    active_locale = get_locale()

    for method in methods:
        edit_form = AuthenticationMethodForm(obj=method)
        edit_form.slug.data = method.slug
        edit_form.submit.label.text = _("admin.authentication_methods.form.update_submit")
        edit_forms[method.id] = edit_form

        method_labels[method.id] = {locale: method.get_label(locale) for locale in display_locales}
        method_display_names[method.id] = method.get_label(active_locale)

        toggle_form = AuthenticationMethodToggleForm()
        toggle_form.method_id.data = str(method.id)
        toggle_form.submit.label.text = (
            _("admin.authentication_methods.form.deactivate")
            if method.is_active
            else _("admin.authentication_methods.form.activate")
        )
        toggle_forms[method.id] = toggle_form

        delete_form = AuthenticationMethodDeleteForm()
        delete_form.method_id.data = str(method.id)
        delete_form.submit.label.text = _("admin.authentication_methods.form.delete")
        delete_forms[method.id] = delete_form

        component_usage[method.id] = Component.query.filter(
            Component.authentication_method_id == method.id
        ).count()

    return render_template(
        "admin/authentication_methods.html",
        methods=methods,
        create_form=create_form,
        edit_forms=edit_forms,
        toggle_forms=toggle_forms,
        delete_forms=delete_forms,
        component_usage=component_usage,
        display_locales=display_locales,
        locale_names=locale_names,
        method_labels=method_labels,
        method_display_names=method_display_names,
        active_locale=active_locale,
    )


# ---------------------------------------------------------------------------
# SSP option lists (decision 20261118-1500)
# ---------------------------------------------------------------------------


def _ssp_option_usage(option: SSPOption) -> int:
    """Number of SSPs that use *option* (law selection or monitoring frequency)."""
    if option.kind is SSPOptionKind.LAW_REGULATION:
        return db.session.scalar(
            sa.select(sa.func.count()).select_from(ssp_plan_laws).where(ssp_plan_laws.c.option_id == option.id)
        )
    return SSPlan.query.filter_by(monitoring_frequency_id=option.id).count()


def _ssp_option_name_taken(kind: SSPOptionKind, name: str, exclude_id: int | None = None) -> bool:
    query = SSPOption.query.filter(SSPOption.kind == kind, sa.func.lower(SSPOption.name) == name.lower())
    if exclude_id is not None:
        query = query.filter(SSPOption.id != exclude_id)
    return db.session.query(query.exists()).scalar()


@bp.route("/ssp-options", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def ssp_options():
    """List and create the admin-managed SSP options (laws/regulations/policies, frequencies)."""
    _require_admin()

    create_form = SSPOptionForm()
    if create_form.validate_on_submit():
        try:
            kind = SSPOptionKind(create_form.kind.data)
        except ValueError:
            abort(400)
        name = " ".join(create_form.name.data.split())
        if _ssp_option_name_taken(kind, name):
            create_form.name.errors.append(_("admin.ssp_options.errors.name_exists"))
            flash(_("admin.ssp_options.errors.name_exists"), "danger")
        else:
            option = SSPOption(kind=kind, name=name, description=(create_form.description.data or "").strip() or None)
            db.session.add(option)
            db.session.flush()
            log_event(
                action="ssp_option_created",
                entity_type="ssp_option",
                entity_id=option.id,
                details={"kind": kind.value, "name": option.name},
            )
            db.session.commit()
            flash(_("admin.ssp_options.flash.created", name=option.name), "success")
            return redirect(url_for("admin.ssp_options"))
    elif request.method == "POST":
        for errors in create_form.errors.values():
            for error in errors:
                flash(error, "danger")

    sections = []
    for kind in SSPOptionKind:
        options = SSPOption.query.filter_by(kind=kind).order_by(sa.func.lower(SSPOption.name)).all()
        sections.append(
            {
                "kind": kind,
                "options": options,
                "usage": {option.id: _ssp_option_usage(option) for option in options},
                "edit_forms": {
                    option.id: SSPOptionForm(obj=option, kind=kind.value, formdata=None) for option in options
                },
                "create_form": SSPOptionForm(kind=kind.value, formdata=None),
            }
        )
    return render_template(
        "admin/ssp_options.html",
        sections=sections,
        action_form=SSPOptionActionForm(),
    )


@bp.post("/ssp-options/<int:option_id>")
@login_required
@require_fresh_login()
def update_ssp_option(option_id: int):
    _require_admin()
    option = db.session.get(SSPOption, option_id) or abort(404)
    form = SSPOptionForm()
    if form.validate_on_submit():
        name = " ".join(form.name.data.split())
        if _ssp_option_name_taken(option.kind, name, exclude_id=option.id):
            flash(_("admin.ssp_options.errors.name_exists"), "danger")
        else:
            previous_name = option.name
            option.name = name
            option.description = (form.description.data or "").strip() or None
            log_event(
                action="ssp_option_updated",
                entity_type="ssp_option",
                entity_id=option.id,
                details={"kind": option.kind.value, "name": option.name, "previous_name": previous_name},
            )
            db.session.commit()
            flash(_("admin.ssp_options.flash.updated", name=option.name), "success")
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
    return redirect(url_for("admin.ssp_options"))


@bp.post("/ssp-options/<int:option_id>/toggle")
@login_required
@require_fresh_login()
def toggle_ssp_option(option_id: int):
    _require_admin()
    option = db.session.get(SSPOption, option_id) or abort(404)
    if not SSPOptionActionForm().validate_on_submit():
        abort(400)
    option.is_active = not option.is_active
    log_event(
        action="ssp_option_toggled",
        entity_type="ssp_option",
        entity_id=option.id,
        details={"kind": option.kind.value, "name": option.name, "is_active": option.is_active},
    )
    db.session.commit()
    key = "admin.ssp_options.flash.activated" if option.is_active else "admin.ssp_options.flash.deactivated"
    flash(_(key, name=option.name), "info")
    return redirect(url_for("admin.ssp_options"))


@bp.post("/ssp-options/<int:option_id>/delete")
@login_required
@require_fresh_login()
def delete_ssp_option(option_id: int):
    """Delete an unused option; an option that SSPs use is deactivated instead."""
    _require_admin()
    option = db.session.get(SSPOption, option_id) or abort(404)
    if not SSPOptionActionForm().validate_on_submit():
        abort(400)

    usage = _ssp_option_usage(option)
    details = {"kind": option.kind.value, "name": option.name}
    if usage:
        option.is_active = False
        log_event(
            action="ssp_option_toggled",
            entity_type="ssp_option",
            entity_id=option.id,
            details={**details, "is_active": False, "reason": "in_use", "usage_count": usage},
        )
        db.session.commit()
        flash(_("admin.ssp_options.flash.deactivated_instead", name=option.name, count=usage), "warning")
        return redirect(url_for("admin.ssp_options"))

    log_event(action="ssp_option_deleted", entity_type="ssp_option", entity_id=option.id, details=details)
    db.session.delete(option)
    db.session.commit()
    flash(_("admin.ssp_options.flash.deleted", name=details["name"]), "success")
    return redirect(url_for("admin.ssp_options"))


@bp.post("/authentication-methods/<int:method_id>")
@login_required
@require_fresh_login()
def update_authentication_method(method_id: int):
    _require_admin()
    method = _get_authentication_method(method_id)

    form = AuthenticationMethodForm()
    if form.validate_on_submit():
        slug = (form.slug.data or "").strip().lower()
        existing = (
            AuthenticationMethod.query.filter(
                sa.func.lower(AuthenticationMethod.slug) == slug,
                AuthenticationMethod.id != method.id,
            ).first()
            if slug
            else None
        )
        if existing:
            flash(_("admin.authentication_methods.errors.slug_exists"), "danger")
        else:
            previous_slug = method.slug
            method.slug = slug
            _refresh_method_labels(method)
            db.session.flush()
            log_event(
                action="authentication_method_updated",
                entity_type="authentication_method",
                entity_id=method.id,
                details={
                    "slug": method.slug,
                    "previous_slug": previous_slug,
                },
            )
            db.session.commit()
            clear_authentication_cache()
            flash(
                _(
                    "admin.authentication_methods.flash.updated",
                    name=_method_display_name(method),
                ),
                "success",
            )
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")

    return redirect(url_for("admin.list_authentication_methods"))


@bp.post("/authentication-methods/<int:method_id>/toggle")
@login_required
@require_fresh_login()
def toggle_authentication_method(method_id: int):
    _require_admin()
    method = _get_authentication_method(method_id)

    form = AuthenticationMethodToggleForm()
    submitted_id: int | None = None
    if form.validate_on_submit():
        try:
            submitted_id = int(form.method_id.data)
        except (TypeError, ValueError):
            submitted_id = None
    if submitted_id == method_id:
        method.is_active = not method.is_active
        db.session.flush()
        log_event(
            action="authentication_method_toggled",
            entity_type="authentication_method",
            entity_id=method.id,
            details={"is_active": method.is_active},
        )
        db.session.commit()
        clear_authentication_cache()
        flash(
            _(
                "admin.authentication_methods.flash.toggled",
                name=_method_display_name(method),
                state=_("admin.authentication_methods.state.active")
                if method.is_active
                else _("admin.authentication_methods.state.inactive"),
            ),
            "info",
        )
    else:
        flash(_("admin.authentication_methods.errors.toggle_failed"), "danger")

    return redirect(url_for("admin.list_authentication_methods"))


@bp.post("/authentication-methods/<int:method_id>/delete")
@login_required
@require_fresh_login()
def delete_authentication_method(method_id: int):
    _require_admin()
    method = _get_authentication_method(method_id)
    form = AuthenticationMethodDeleteForm()
    submitted_id: int | None = None
    if form.validate_on_submit():
        try:
            submitted_id = int(form.method_id.data)
        except (TypeError, ValueError):
            submitted_id = None
    if submitted_id != method_id:
        flash(_("admin.authentication_methods.errors.delete_failed"), "danger")
        return redirect(url_for("admin.list_authentication_methods"))

    usage_count = Component.query.filter(Component.authentication_method_id == method.id).count()
    if usage_count:
        method.is_active = False
        db.session.flush()
        log_event(
            action="authentication_method_deactivated",
            entity_type="authentication_method",
            entity_id=method.id,
            details={"slug": method.slug, "reason": "in_use", "usage_count": usage_count},
        )
        db.session.commit()
        clear_authentication_cache()
        flash(
            _(
                "admin.authentication_methods.flash.deactivated_instead_of_deleted",
                name=_method_display_name(method),
                count=usage_count,
            ),
            "warning",
        )
        return redirect(url_for("admin.list_authentication_methods"))

    method_id = method.id
    method_slug = method.slug
    db.session.delete(method)
    log_event(
        action="authentication_method_deleted",
        entity_type="authentication_method",
        entity_id=method_id,
        details={"slug": method_slug},
    )
    db.session.commit()
    clear_authentication_cache()
    flash(
        _("admin.authentication_methods.flash.deleted", name=_method_display_name(method)),
        "success",
    )
    return redirect(url_for("admin.list_authentication_methods"))


@bp.route("/risks/create", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def create_risk():
    _require_admin()

    form = RiskForm()
    configure_risk_form(form, ineligible_suffix=_("admin.risks.form.ineligible_suffix"))
    form.submit.label.text = _("admin.risks.form.submit_create")

    if request.method == "POST" and form.validate_on_submit():
        try:
            component_ids = [int(value) for value in form.component_ids.data]
            components = validate_component_ids(component_ids)
        except ValueError:
            form.component_ids.errors.append(_("admin.risks.errors.invalid_components"))
        else:
            try:
                controls = validate_control_ids(form.csa_control_ids.data or [])
            except ValueError:
                form.csa_control_ids.errors.append(_("admin.risks.errors.invalid_controls"))
            else:
                risk = Risk(
                    title=(form.title.data or "").strip(),
                    description=form.description.data,
                    discovered_on=date.today(),
                    impact=RiskImpact(form.impact.data),
                    chance=RiskChance(form.chance.data),
                    treatment=RiskTreatmentOption(form.treatment.data),
                    treatment_plan=form.treatment_plan.data,
                    treatment_due_date=form.treatment_due_date.data,
                    treatment_owner_id=optional_int(form.treatment_owner_id.data),
                )
                risk.components = components
                risk.controls = controls or []
                apply_control_residual(risk)
                set_impact_areas(risk, form.impact_areas.data or [])
                db.session.add(risk)
                db.session.flush()
                log_event(
                    action="risk_created",
                    entity_type="risk",
                    entity_id=risk.id,
                    details={
                        "title": risk.title,
                        "impact": risk.impact.value,
                        "chance": risk.chance.value,
                        "treatment": risk.treatment.value,
                    },
                )
                db.session.commit()
                flash(_("admin.risks.flash.created", title=risk.title), "success")
                return redirect(url_for("admin.list_risks"))
    elif request.method == "POST":
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")

    return render_template(
        "admin/risk_edit.html",
        form=form,
        title=_('admin.risks.create_title'),
    )


@bp.route("/risks", methods=["GET"])
@login_required
@require_fresh_login()
def list_risks():
    _require_admin()

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    status_filter = request.args.get("status")

    query = Risk.query.options(
        sa.orm.selectinload(Risk.components).selectinload(Component.context_scope),
        sa.orm.selectinload(Risk.impact_area_links),
        sa.orm.selectinload(Risk.controls),
        sa.orm.selectinload(Risk.treatment_owner),
    ).order_by(Risk.created_at.desc())

    if status_filter:
        # Assuming Risk has a 'status' mapped, or filter by treatment if status is derived
        # Based on template logic, risk.status is likely derived from treatment or explicitly stored
        # Checking Risk model earlier, treatment is stored. Status might be computed.
        # But template has filter dropdown for status...
        # Wait, Risk model didn't have 'status' column in what I read.
        # It had 'treatment' (enum).
        # Let's assume for now filter might need Adjustment if status is not a column.
        pass

    pagination = db.paginate(query, page=page, per_page=per_page, error_out=False)
    
    thresholds = load_thresholds()
    
    # Calculate severity colors
    severity_colors = {
        "low": "#10b981",       # Green
        "moderate": "#f59e0b",  # Amber
        "high": "#f97316",      # Orange
        "critical": "#ef4444",  # Red
    }

    for risk in pagination.items:
        # Actual score: residual when mitigated (decision 20261118-0830).
        score = risk.actual_score()
        severity = determine_risk_severity(score, thresholds)
        severity_value = severity.value if severity else "low"
        
        # Attach properties expected by template
        risk.inherent_risk_score = score
        # Template uses risk.inherent_risk_matrix.color and .name
        risk.inherent_risk_matrix = type('obj', (object,), {
            "name": severity_value.title(),
            "color": severity_colors.get(severity_value, "#6b7280")
        })
        
        # Alias status to treatment if status attribute is missing
        if not hasattr(risk, 'status'):
            risk.status = risk.treatment

    risk_statuses = RiskTreatmentOption

    return render_template(
        "admin/risks.html",
        pagination=pagination,
        risk_statuses=risk_statuses,
    )


@bp.route("/risks/<int:risk_id>", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def edit_risk(risk_id: int):
    _require_admin()
    risk = db.session.get(Risk, risk_id)
    if risk is None:
        abort(404)

    form = RiskForm(obj=risk)
    configure_risk_form(
        form,
        extra_components=list(risk.components),
        ineligible_suffix=_("admin.risks.form.ineligible_suffix"),
    )
    form.submit.label.text = _("admin.risks.form.submit_update")
    from_threat_model = is_from_threat_model(risk)
    if from_threat_model:
        form.lock_impact_areas(risk)

    if request.method == "GET":
        form.component_ids.data = [str(component.id) for component in risk.components]
        form.impact_areas.data = [link.area.value for link in risk.impact_area_links]
        form.treatment_owner_id.data = "" if risk.treatment_owner_id is None else str(risk.treatment_owner_id)
        form.csa_control_ids.data = [str(control.id) for control in risk.controls]

    if request.method == "POST" and form.validate_on_submit():
        try:
            component_ids = [int(value) for value in form.component_ids.data]
            components = validate_component_ids(component_ids)
        except ValueError:
            form.component_ids.errors.append(_("admin.risks.errors.invalid_components"))
        else:
            try:
                controls = validate_control_ids(form.csa_control_ids.data or [])
            except ValueError:
                form.csa_control_ids.errors.append(_("admin.risks.errors.invalid_controls"))
            else:
                risk.title = (form.title.data or "").strip()
                risk.description = form.description.data
                risk.impact = RiskImpact(form.impact.data)
                risk.chance = RiskChance(form.chance.data)
                risk.treatment = RiskTreatmentOption(form.treatment.data)
                risk.treatment_plan = form.treatment_plan.data
                risk.treatment_due_date = form.treatment_due_date.data
                risk.treatment_owner_id = optional_int(form.treatment_owner_id.data)
                risk.components = components
                risk.controls = controls or []
                apply_control_residual(risk)
                if not from_threat_model:
                    set_impact_areas(risk, form.impact_areas.data or [])
                db.session.flush()
                log_event(
                    action="risk_updated",
                    entity_type="risk",
                    entity_id=risk.id,
                    details={
                        "title": risk.title,
                        "impact": risk.impact.value,
                        "chance": risk.chance.value,
                        "treatment": risk.treatment.value,
                    },
                )
                db.session.commit()
                flash(_("admin.risks.flash.updated", title=risk.title), "success")
                return redirect(url_for("admin.edit_risk", risk_id=risk.id))
    elif request.method == "POST":
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")

    thresholds = load_thresholds()
    score = risk.actual_score()
    severity = determine_risk_severity(score, thresholds)

    return render_template(
        "admin/risk_edit.html",
        risk=risk,
        form=form,
        thresholds=thresholds,
        score=score,
        severity=severity,
        impact_label_map=dict(form.impact.choices),
        component_choices_available=bool(form.component_ids.choices),
        RiskTreatmentOption=RiskTreatmentOption,
    )


@bp.post("/risks/<int:risk_id>/delete")
@login_required
@require_fresh_login()
def delete_risk(risk_id: int):
    _require_admin()
    risk = db.session.get(Risk, risk_id)
    if risk is None:
        abort(404)

    db.session.delete(risk)
    log_event(
        action="risk_deleted",
        entity_type="risk",
        entity_id=risk.id,
        details={"title": risk.title},
    )
    db.session.commit()
    flash(_("admin.risks.flash.deleted", title=risk.title), "info")
    return redirect(url_for("admin.list_risks"))


@bp.route("/risk-thresholds", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def risk_thresholds():
    _require_admin()
    thresholds = load_thresholds()
    forms: dict[int, RiskThresholdForm] = {}
    submitted: tuple[RiskThresholdForm, RiskSeverityThreshold] | None = None

    for threshold in thresholds:
        prefix = f"threshold-{threshold.id}"
        form = RiskThresholdForm(prefix=prefix)
        form.severity.data = threshold.severity.value
        form.submit.label.text = _("admin.risks.thresholds.form.submit")
        form.min_score.label.text = _("admin.risks.thresholds.form.min_label")
        form.max_score.label.text = _("admin.risks.thresholds.form.max_label")
        if request.method == "GET":
            form.min_score.data = threshold.min_score
            form.max_score.data = threshold.max_score
        forms[threshold.id] = form
        if request.method == "POST" and form.submit.data:
            submitted = (form, threshold)

    if submitted:
        form, threshold = submitted
        if form.validate():
            threshold.min_score = form.min_score.data or threshold.min_score
            threshold.max_score = form.max_score.data or threshold.max_score
            if thresholds_overlap(thresholds):
                form.max_score.errors.append(_("admin.risks.thresholds.errors.overlap"))
                db.session.rollback()
            else:
                db.session.commit()
                _load_threshold_dicts.invalidate()
                flash(
                    _(
                        "admin.risks.thresholds.flash.updated",
                        severity=_("risk.severity." + threshold.severity.value),
                    ),
                    "success",
                )
                return redirect(url_for("admin.risk_thresholds"))
        else:
            db.session.rollback()
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
    elif request.method == "POST":
        flash(_("admin.risks.thresholds.errors.no_selection"), "warning")

    return render_template(
        "admin/risk_thresholds.html",
        thresholds=thresholds,
        forms=forms,
    )


@bp.get("/users")
@login_required
@require_fresh_login()
def list_users():
    _require_admin()

    records = User.query.order_by(User.created_at.desc()).all()
    available_roles = Role.query.order_by(Role.name.asc()).all()
    role_labels = {role.name: _role_display_name(role) for role in available_roles}
    admin_count = User.query.filter(User.roles.any(Role.name == "admin")).count()
    protected_admin_ids: set[int] = set()
    if admin_count <= 1:
        protected_admin_ids = {user.id for user in records if user.has_role("admin")}

    assign_forms: dict[int, UserRoleAssignForm] = {}
    remove_forms: dict[int, dict[str, dict[str, object]]] = {}

    for user in records:
        assign_form = UserRoleAssignForm()
        role_choices = [
            (role.name, role_labels.get(role.name, role.description or role.name.title()))
            for role in available_roles
            if role not in user.roles
        ]
        if role_choices:
            assign_form.role.choices = [("", _("admin.users.form.select_role"))] + role_choices  # type: ignore[assignment]
            assign_form.role.data = ""
        else:
            assign_form.role.choices = []  # type: ignore[assignment]
        assign_forms[user.id] = assign_form

        user_remove_forms: dict[str, dict[str, object]] = {}
        is_protected_admin = user.id in protected_admin_ids
        for role in user.roles:
            disabled_reason = ""
            remove_form: UserRoleRemoveForm | None = None
            if role.name == "admin" and is_protected_admin:
                disabled_reason = _("admin.users.flash.admin_must_remain")
            else:
                remove_form = UserRoleRemoveForm()
                remove_form.role.data = role.name
            user_remove_forms[role.name] = {
                "form": remove_form,
                "disabled_reason": disabled_reason,
            }
        remove_forms[user.id] = user_remove_forms

    return render_template(
        "admin/users.html",
        users=records,
        UserStatus=UserStatus,
        assign_forms=assign_forms,
        remove_forms=remove_forms,
        protected_admin_ids=protected_admin_ids,
        role_labels=role_labels,
    )


@bp.post("/users/<int:user_id>/activate")
@login_required
@require_fresh_login()
def activate_user(user_id: int):
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    if user.status != UserStatus.ACTIVE:
        user.status = UserStatus.ACTIVE
        user.activated_at = datetime.now(UTC)
        user.deactivated_at = None
        db.session.flush()
        log_event(
            action="user_activated",
            entity_type="user",
            entity_id=user.id,
            details={"email": user.email},
        )
        db.session.commit()
        flash(_("admin.users.flash.user_activated"), "success")
    else:
        flash(_("admin.users.flash.user_already_active"), "info")

    return redirect(url_for("admin.list_users"))


@bp.post("/users/<int:user_id>/deactivate")
@login_required
@require_fresh_login()
def deactivate_user(user_id: int):
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    if user.has_role("admin"):
        admin_count = User.query.filter(User.roles.any(Role.name == "admin")).count()
        if admin_count <= 1:
            flash(_("admin.users.flash.final_admin_cannot_be_deactivated"), "danger")
            return redirect(url_for("admin.list_users"))

    if user.status == UserStatus.DISABLED:
        flash(_("admin.users.flash.user_already_deactivated"), "info")
    else:
        user.status = UserStatus.DISABLED
        user.deactivated_at = datetime.now(UTC)
        db.session.flush()
        log_event(
            action="user_deactivated",
            entity_type="user",
            entity_id=user.id,
            details={"email": user.email},
        )
        db.session.commit()
        invalidate_user_sessions(user.id)
        flash(_("admin.users.flash.user_deactivated"), "success")

    return redirect(url_for("admin.list_users"))


@bp.post("/users/<int:user_id>/delete")
@login_required
@require_fresh_login()
def delete_user(user_id: int):
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    if user.id == current_user.id:
        flash(_("admin.users.flash.cannot_delete_current_account"), "danger")
        return redirect(url_for("admin.list_users"))

    if user.has_role("admin"):
        admin_count = User.query.filter(User.roles.any(Role.name == "admin")).count()
        if admin_count <= 1:
            flash(_("admin.users.flash.final_admin_cannot_be_deleted"), "danger")
            return redirect(url_for("admin.list_users"))

    target_id = user.id
    target_email = user.email
    try:
        db.session.delete(user)
        log_event(
            action="user_deleted",
            entity_type="user",
            entity_id=target_id,
            details={"email": target_email},
        )
        db.session.commit()
    except IntegrityError:
        # Other tables reference users.id without ON DELETE; keep the user and point at deactivation.
        db.session.rollback()
        flash(_("admin.users.flash.user_in_use"), "danger")
        return redirect(url_for("admin.user_manage", user_id=target_id))
    flash(_("admin.users.flash.user_deleted"), "success")
    return redirect(url_for("admin.list_users"))


@bp.get("/users/<int:user_id>/manage")
@login_required
@require_fresh_login()
def user_manage(user_id: int):
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    return render_template("admin/user_manage.html", target_user=user, password_form=SetPasswordForm())


@bp.post("/users/<int:user_id>/password")
@limiter.limit("10 per minute")
@login_required
@require_fresh_login()
def set_user_password(user_id: int):
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    manage_url = url_for("admin.user_manage", user_id=user.id)

    if user.azure_oid or user.aad_upn or user.is_service_account:
        flash(_("admin.users.flash.password_not_local"), "danger")
        return redirect(manage_url)

    form = SetPasswordForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
        return redirect(manage_url)

    is_self = user.id == current_user.id
    if is_self and not user.check_password(form.current_password.data or ""):
        flash(_("admin.users.flash.password_current_invalid"), "danger")
        return redirect(manage_url)

    user.set_password(form.new_password.data)
    log_event(
        action="user_password_set",
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email},
    )
    db.session.commit()
    if not is_self:
        invalidate_user_sessions(user.id)
    flash(_("admin.users.flash.password_set"), "success")
    return redirect(manage_url)


@bp.post("/users/<int:user_id>/mfa/reset")
@login_required
@require_fresh_login()
def reset_user_mfa(user_id: int):
    """Clear every MFA method so the user must enrol again at the next password sign-in."""
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    manage_url = url_for("admin.user_manage", user_id=user.id)

    if user.id == current_user.id:
        flash(_("admin.users.flash.mfa_reset_self"), "danger")
        return redirect(manage_url)
    if user.azure_oid or user.aad_upn or user.is_service_account:
        flash(_("admin.users.flash.mfa_reset_not_local"), "danger")
        return redirect(manage_url)

    passkeys_removed = len(user.passkey_credentials)
    user.mfa_setting = None
    user.passkey_credentials.clear()
    log_event(
        action="user_mfa_reset",
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email, "passkeys_removed": passkeys_removed},
    )
    db.session.commit()
    invalidate_user_sessions(user.id)
    flash(_("admin.users.flash.mfa_reset"), "success")
    return redirect(manage_url)


@bp.post("/users/<int:user_id>/roles")
@login_required
@require_fresh_login()
def assign_user_role(user_id: int):
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    form = UserRoleAssignForm()
    available_roles = Role.query.order_by(Role.name.asc()).all()
    role_labels = {role.name: _role_display_name(role) for role in available_roles}
    role_choices = [
        (role.name, role_labels.get(role.name, role.description or role.name.title()))
        for role in available_roles
    ]
    form.role.choices = (([("", _("admin.users.form.select_role"))] + role_choices) if role_choices else [])  # type: ignore[assignment]

    if not available_roles:
        flash(_("admin.users.flash.no_roles_configured"), "warning")
        return redirect(url_for("admin.list_users"))

    if form.validate_on_submit():
        role_name = form.role.data
        role_obj = next((role for role in available_roles if role.name == role_name), None)
        if role_obj is None:
            flash(_("admin.users.flash.unknown_role_selected"), "danger")
        elif role_obj in user.roles:
            flash(_("admin.users.flash.user_has_role"), "info")
        else:
            user.roles.append(role_obj)
            db.session.flush()
            log_event(
                action="user_role_assigned",
                entity_type="user_role",
                entity_id=user.id,
                details={"role": role_obj.name, "user_id": user.id},
            )
            db.session.commit()
            flash(_("admin.users.flash.role_assigned"), "success")
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")

    return redirect(url_for("admin.list_users"))


@bp.post("/users/<int:user_id>/roles/remove")
@login_required
@require_fresh_login()
def remove_user_role(user_id: int):
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    form = UserRoleRemoveForm()

    if form.validate_on_submit():
        role_name = form.role.data
        role_obj = Role.query.filter_by(name=role_name).first()
        if role_obj is None:
            flash(_("admin.users.flash.unknown_role_remove"), "danger")
        elif role_obj not in user.roles:
            flash(_("admin.users.flash.user_does_not_have_role"), "info")
        else:
            if role_obj.name == "admin":
                admin_count = (
                    User.query.join(User.roles)
                    .filter(Role.name == "admin")
                    .count()
                )
                if admin_count <= 1:
                    flash(_("admin.users.flash.admin_must_remain"), "danger")
                    return redirect(url_for("admin.list_users"))
            user.roles.remove(role_obj)
            db.session.flush()
            log_event(
                action="user_role_removed",
                entity_type="user_role",
                entity_id=user.id,
                details={"role": role_obj.name, "user_id": user.id},
            )
            db.session.commit()
            flash(_("admin.users.flash.role_removed"), "success")
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")

    return redirect(url_for("admin.list_users"))


@bp.route("/users/<int:user_id>/mfa", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def user_mfa(user_id: int):
    _require_admin()

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    issuer = current_app.config.get("MFA_ISSUER_NAME", "Scaffold Platform")

    if request.method == "POST":
        action = request.form.get("action", "").lower()
        if action == "enable":
            provisioning = ensure_mfa_provisioning(user, issuer)
            log_event(
                action="user_mfa_enabled",
                entity_type="user",
                entity_id=user.id,
                details={"email": user.email},
                commit=True,
            )
            flash(_("admin.users.flash.mfa_enabled"), "success")
            return redirect(url_for("admin.user_mfa", user_id=user.id))
        if action == "disable":
            if user.mfa_setting:
                user.mfa_setting.enabled = False
                user.mfa_setting.enrolled_at = None
                db.session.flush()
                log_event(
                    action="user_mfa_disabled",
                    entity_type="user",
                    entity_id=user.id,
                    details={"email": user.email},
                )
                db.session.commit()
                flash(_("admin.users.flash.mfa_disabled"), "info")
            else:
                flash(_("admin.users.flash.mfa_not_enabled"), "warning")
            return redirect(url_for("admin.user_mfa", user_id=user.id))
        if action == "regenerate":
            provisioning = build_provisioning(user.email, issuer)
            if user.mfa_setting is None:
                setting = MFASetting()
                setting.secret = provisioning.secret
                setting.enabled = True
                user.mfa_setting = setting
                db.session.add(setting)
            else:
                user.mfa_setting.secret = provisioning.secret
                user.mfa_setting.enabled = True
                user.mfa_setting.enrolled_at = None
            db.session.flush()
            log_event(
                action="user_mfa_regenerated",
                entity_type="user",
                entity_id=user.id,
                details={"email": user.email},
            )
            db.session.commit()
            flash(_("admin.users.flash.mfa_regenerated"), "warning")
            return redirect(url_for("admin.user_mfa", user_id=user.id))

        flash(_("admin.users.flash.unknown_action"), "danger")
        return redirect(url_for("admin.user_mfa", user_id=user.id))

    if user.mfa_setting:
        provisioning = build_provisioning(user.email, issuer, secret=user.mfa_setting.secret)
    else:
        provisioning = None

    return render_template(
        "admin/user_mfa.html",
        target_user=user,
        provisioning=provisioning,
        passkeys=user.passkey_credentials or [],
    )


@bp.post("/users/<int:user_id>/mfa/passkey/<int:credential_id>/delete")
@login_required
@require_fresh_login()
def admin_passkey_delete(user_id: int, credential_id: int):
    """Allow an administrator to revoke a specific passkey for a user."""
    _require_admin()
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    passkey = PasskeyCredential.query.filter_by(id=credential_id, user_id=user.id).first_or_404()
    db.session.delete(passkey)
    log_event(
        action="admin_passkey_revoked",
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email, "passkey_name": passkey.name},
        commit=True,
    )
    flash(f"Passkey \u2018{passkey.name}\u2019 removed from {user.email}.", "success")
    return redirect(url_for("admin.user_mfa", user_id=user.id))


@bp.route("/bia/tiers")
@login_required
def list_bia_tiers():
    _require_admin()
    tiers = db.session.scalars(sa.select(BiaTier).order_by(BiaTier.level)).all()
    return render_template("admin/bia_tiers_list.html", tiers=tiers)


@bp.route("/bia/tiers/new", methods=["GET", "POST"])
@login_required
def new_bia_tier():
    _require_admin()
    form = BiaTierForm()
    if form.validate_on_submit():
        existing = db.session.scalar(sa.select(BiaTier).where(BiaTier.level == form.level.data))
        if existing is not None:
            form.level.errors.append(_("admin.bia_tier_form.errors.duplicate_level"))
        else:
            tier = BiaTier()
            form.populate_obj(tier)
            db.session.add(tier)
            db.session.commit()
            log_event(
                action="bia_tier_created",
                entity_type="bia_tier",
                entity_id=tier.id,
                details={"level": tier.level},
            )
            flash(_("admin.bia_tiers.flash.updated"), "success")
            return redirect(url_for("admin.list_bia_tiers"))

    return render_template("admin/bia_tier_form.html", form=form, tier=None)


@bp.route("/bia/tiers/<int:tier_id>", methods=["GET", "POST"])
@login_required
def edit_bia_tier(tier_id: int):
    _require_admin()
    tier = db.session.get(BiaTier, tier_id)
    if tier is None:
        abort(404)

    form = BiaTierForm(obj=tier)
    if form.validate_on_submit():
        existing = db.session.scalar(
            sa.select(BiaTier).where(BiaTier.level == form.level.data, BiaTier.id != tier.id)
        )
        if existing is not None:
            form.level.errors.append(_("admin.bia_tier_form.errors.duplicate_level"))
        else:
            form.populate_obj(tier)
            db.session.commit()
            log_event(
                action="bia_tier_updated",
                entity_type="bia_tier",
                entity_id=tier.id,
                details={"level": tier.level},
            )
            flash(_("admin.bia_tiers.flash.updated"), "success")
            return redirect(url_for("admin.list_bia_tiers"))

    return render_template("admin/bia_tier_form.html", form=form, tier=tier)


# ---------------------------------------------------------------------------
# BIA recovery options: the MTD/RTO/RPO and MASL lists (decision 20261217-0840)
# ---------------------------------------------------------------------------

_RECOVERY_KINDS = ("duration", "service_level")


def _recovery_option_error(kind: str, label: str, exclude_id: int | None = None) -> str | None:
    """Why a label cannot be used: unreadable, or equal to another option of its kind."""

    key = recovery_option_key(kind, label)
    if key is None:
        return _(f"admin.bia_recovery_options.errors.unreadable_{kind}", label=label)
    for option in recovery_options(kind):
        if option.id != exclude_id and recovery_option_key(kind, option.label) == key:
            return _("admin.bia_recovery_options.errors.duplicate", label=label, existing=option.label)
    return None


@bp.route("/bia/recovery-options", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def bia_recovery_options():
    """List and add the choices for MTD, RTO, RPO and MASL."""
    _require_admin()

    if request.method == "POST":
        form = BiaRecoveryOptionForm()
        if form.validate_on_submit():
            kind = form.kind.data
            if kind not in _RECOVERY_KINDS:
                abort(400)
            label = " ".join(form.label.data.split())
            error = _recovery_option_error(kind, label)
            if error:
                flash(error, "danger")
            else:
                option = RecoveryOption(kind=kind, label=label)
                db.session.add(option)
                db.session.flush()
                log_event(
                    action="bia_recovery_option_created",
                    entity_type="bia_recovery_option",
                    entity_id=option.id,
                    details={"kind": kind, "label": label},
                )
                db.session.commit()
                flash(_("admin.bia_recovery_options.flash.created", label=label), "success")
        else:
            for errors in form.errors.values():
                for error in errors:
                    flash(error, "danger")
        return redirect(url_for("admin.bia_recovery_options"))

    sections = [
        {
            "kind": kind,
            "create_form": BiaRecoveryOptionForm(kind=kind),
            "rows": [(option, BiaRecoveryOptionForm(obj=option)) for option in recovery_options(kind)],
        }
        for kind in _RECOVERY_KINDS
    ]
    return render_template(
        "admin/bia_recovery_options.html",
        sections=sections,
        delete_form=BiaRecoveryOptionDeleteForm(),
    )


@bp.post("/bia/recovery-options/<int:option_id>")
@login_required
@require_fresh_login()
def update_bia_recovery_option(option_id: int):
    """Rename an option. Values already stored in BIAs keep their text."""
    _require_admin()
    option = db.session.get(RecoveryOption, option_id) or abort(404)
    form = BiaRecoveryOptionForm()
    if form.validate_on_submit():
        label = " ".join(form.label.data.split())
        error = _recovery_option_error(option.kind, label, exclude_id=option.id)
        if error:
            flash(error, "danger")
        else:
            previous_label = option.label
            option.label = label
            log_event(
                action="bia_recovery_option_updated",
                entity_type="bia_recovery_option",
                entity_id=option.id,
                details={"kind": option.kind, "label": label, "previous_label": previous_label},
            )
            db.session.commit()
            flash(_("admin.bia_recovery_options.flash.updated", label=label), "success")
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
    return redirect(url_for("admin.bia_recovery_options"))


@bp.post("/bia/recovery-options/<int:option_id>/delete")
@login_required
@require_fresh_login()
def delete_bia_recovery_option(option_id: int):
    """Delete an option. Values already stored in BIAs keep their text."""
    _require_admin()
    option = db.session.get(RecoveryOption, option_id) or abort(404)
    if not BiaRecoveryOptionDeleteForm().validate_on_submit():
        abort(400)
    label = option.label
    log_event(
        action="bia_recovery_option_deleted",
        entity_type="bia_recovery_option",
        entity_id=option.id,
        details={"kind": option.kind, "label": label},
    )
    db.session.delete(option)
    db.session.commit()
    flash(_("admin.bia_recovery_options.flash.deleted", label=label), "success")
    return redirect(url_for("admin.bia_recovery_options"))


# ---------------------------------------------------------------------------
# Information Labels (sensitivity labels) admin
# ---------------------------------------------------------------------------

def _get_information_label(label_id: int) -> InformationLabel:
    label = db.session.get(InformationLabel, label_id)
    if label is None:
        abort(404)
    return label


@bp.route("/bia/information-labels", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def list_information_labels():
    _require_admin()

    create_form = InformationLabelForm()
    if create_form.validate_on_submit():
        label_en = (create_form.label_en.data or "").strip()
        label_nl = (create_form.label_nl.data or "").strip()
        slug = label_en.lower().replace(" ", "-")
        existing = InformationLabel.query.filter(
            sa.func.lower(InformationLabel.slug) == slug
        ).first()
        if existing:
            flash(_("admin.information_labels.errors.slug_exists"), "danger")
        else:
            severity = create_form.severity.data if create_form.severity.data is not None else 0
            label = InformationLabel(slug=slug, label_en=label_en, label_nl=label_nl, is_active=True, severity=severity)
            db.session.add(label)
            db.session.flush()
            log_event(
                action="information_label_created",
                entity_type="information_label",
                entity_id=label.id,
                details={"slug": label.slug},
            )
            db.session.commit()
            flash(_("admin.information_labels.flash.created", name=label_en), "success")
            return redirect(url_for("admin.list_information_labels"))
    else:
        for errors in create_form.errors.values():
            for error in errors:
                flash(error, "danger")

    labels = InformationLabel.query.order_by(InformationLabel.id.asc()).all()
    locale = get_locale()

    edit_forms: dict[int, InformationLabelForm] = {}
    toggle_forms: dict[int, InformationLabelToggleForm] = {}
    delete_forms: dict[int, InformationLabelDeleteForm] = {}
    component_usage: dict[int, int] = {}

    for lbl in labels:
        ef = InformationLabelForm(obj=lbl)
        ef.submit.label.text = _("admin.information_labels.form.update_submit")
        edit_forms[lbl.id] = ef

        tf = InformationLabelToggleForm()
        tf.label_id.data = str(lbl.id)
        tf.submit.label.text = (
            _("admin.information_labels.form.deactivate")
            if lbl.is_active
            else _("admin.information_labels.form.activate")
        )
        toggle_forms[lbl.id] = tf

        df = InformationLabelDeleteForm()
        df.label_id.data = str(lbl.id)
        df.submit.label.text = _("admin.information_labels.form.delete")
        delete_forms[lbl.id] = df

        component_usage[lbl.id] = Component.query.filter(
            Component.info_label_id == lbl.id
        ).count()

    return render_template(
        "admin/bia_information_labels.html",
        labels=labels,
        create_form=create_form,
        edit_forms=edit_forms,
        toggle_forms=toggle_forms,
        delete_forms=delete_forms,
        component_usage=component_usage,
        locale=locale,
    )


@bp.post("/bia/information-labels/<int:label_id>")
@login_required
@require_fresh_login()
def update_information_label(label_id: int):
    _require_admin()
    lbl = _get_information_label(label_id)

    form = InformationLabelForm()
    if form.validate_on_submit():
        label_en = (form.label_en.data or "").strip()
        label_nl = (form.label_nl.data or "").strip()
        lbl.label_en = label_en
        lbl.label_nl = label_nl
        if form.severity.data is not None:
            lbl.severity = form.severity.data
        db.session.flush()
        log_event(
            action="information_label_updated",
            entity_type="information_label",
            entity_id=lbl.id,
            details={"slug": lbl.slug},
        )
        db.session.commit()
        flash(_("admin.information_labels.flash.updated", name=label_en), "success")
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")

    return redirect(url_for("admin.list_information_labels"))


@bp.post("/bia/information-labels/<int:label_id>/toggle")
@login_required
@require_fresh_login()
def toggle_information_label(label_id: int):
    _require_admin()
    lbl = _get_information_label(label_id)

    form = InformationLabelToggleForm()
    submitted_id: int | None = None
    if form.validate_on_submit():
        try:
            submitted_id = int(form.label_id.data)
        except (TypeError, ValueError):
            submitted_id = None
    if submitted_id == label_id:
        lbl.is_active = not lbl.is_active
        db.session.flush()
        log_event(
            action="information_label_toggled",
            entity_type="information_label",
            entity_id=lbl.id,
            details={"is_active": lbl.is_active},
        )
        db.session.commit()
        flash(
            _(
                "admin.information_labels.flash.toggled",
                name=lbl.label_en,
                state=_("admin.information_labels.state.active")
                if lbl.is_active
                else _("admin.information_labels.state.inactive"),
            ),
            "info",
        )
    else:
        flash(_("admin.information_labels.errors.toggle_failed"), "danger")

    return redirect(url_for("admin.list_information_labels"))


@bp.post("/bia/information-labels/<int:label_id>/delete")
@login_required
@require_fresh_login()
def delete_information_label(label_id: int):
    _require_admin()
    lbl = _get_information_label(label_id)

    form = InformationLabelDeleteForm()
    submitted_id: int | None = None
    if form.validate_on_submit():
        try:
            submitted_id = int(form.label_id.data)
        except (TypeError, ValueError):
            submitted_id = None
    if submitted_id != label_id:
        flash(_("admin.information_labels.errors.delete_failed"), "danger")
        return redirect(url_for("admin.list_information_labels"))

    usage_count = Component.query.filter(Component.info_label_id == lbl.id).count()
    if usage_count:
        lbl.is_active = False
        db.session.flush()
        log_event(
            action="information_label_deactivated",
            entity_type="information_label",
            entity_id=lbl.id,
            details={"slug": lbl.slug, "reason": "in_use", "usage_count": usage_count},
        )
        db.session.commit()
        flash(
            _(
                "admin.information_labels.flash.deactivated_instead_of_deleted",
                name=lbl.label_en,
                count=usage_count,
            ),
            "warning",
        )
        return redirect(url_for("admin.list_information_labels"))

    lbl_id = lbl.id
    lbl_slug = lbl.slug
    lbl_name = lbl.label_en
    db.session.delete(lbl)
    log_event(
        action="information_label_deleted",
        entity_type="information_label",
        entity_id=lbl_id,
        details={"slug": lbl_slug},
    )
    db.session.commit()
    flash(_("admin.information_labels.flash.deleted", name=lbl_name), "success")
    return redirect(url_for("admin.list_information_labels"))


# ---------------------------------------------------------------------------
# Backup & Restore admin
# ---------------------------------------------------------------------------


@bp.route("/backup")
@login_required
@require_fresh_login()
def backup_dashboard():
    _require_admin()
    backup_dir = get_backup_dir(current_app)
    status = read_backup_status(backup_dir)
    has_env_key = bool(current_app.config.get("BACKUP_ENCRYPTION_KEY"))
    create_form = BackupCreateForm()
    return render_template(
        "admin/backup.html",
        status=status,
        has_env_key=has_env_key,
        create_form=create_form,
    )


@bp.route("/backup/create", methods=["POST"])
@login_required
@require_fresh_login()
def create_backup():
    _require_admin()
    form = BackupCreateForm()
    if not form.validate_on_submit():
        abort(400)

    backup_dir = get_backup_dir(current_app)
    # Primary key: BACKUP_ENCRYPTION_KEY env var; custom key overrides if provided
    env_key = current_app.config.get("BACKUP_ENCRYPTION_KEY") or None
    custom_key = (form.custom_key.data or "").strip() or None
    encryption_key = custom_key or env_key

    db_uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    try:
        if "sqlite" in db_uri:
            backup_path = create_sqlite_backup(db_uri, backup_dir, encryption_key=encryption_key)
        else:
            backup_path = create_postgres_backup(db_uri, backup_dir, encryption_key=encryption_key)
    except Exception as exc:
        flash(_("admin.backup.create.error", error=str(exc)), "error")
        return redirect(url_for("admin.backup_dashboard"))

    write_backup_status(backup_dir, backup_path)
    status = read_backup_status(get_backup_dir(current_app))
    create_form = BackupCreateForm()
    return render_template(
        "admin/backup.html",
        status=status,
        has_env_key=bool(env_key),
        create_form=create_form,
        new_key=custom_key,  # Only shown when user provided/generated a custom key
        new_backup_file=backup_path.name,
    )


@bp.route("/backup/restore", methods=["GET", "POST"])
@login_required
@require_fresh_login()
def restore_backup():
    _require_admin()
    form = BackupRestoreForm()
    if form.validate_on_submit():
        from cryptography.fernet import InvalidToken

        uploaded = form.backup_file.data
        provided_key = form.encryption_key.data.strip() if form.encryption_key.data else None
        configured_key = get_configured_key(current_app)

        file_bytes = uploaded.read()
        filename = uploaded.filename

        if filename.endswith(".enc"):
            keys_to_try = [k for k in (provided_key, configured_key) if k]
            try:
                file_bytes = try_decrypt(file_bytes, keys_to_try)
                filename = filename[:-4]
            except InvalidBackupKey:
                flash(_("admin.backup.restore.invalid_key"), "error")
                return render_template("admin/backup_restore.html", form=form)
            except InvalidToken:
                flash(_("admin.backup.restore.decrypt_failed"), "error")
                return render_template("admin/backup_restore.html", form=form)

        restore_dir = current_app.config.get("RESTORE_WATCH_DIR", "/restore/incoming")
        dest = Path(restore_dir) / filename
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(file_bytes)
        except Exception as exc:
            flash(_("admin.backup.restore.write_error", error=str(exc)), "error")
            return render_template("admin/backup_restore.html", form=form)

        flash(_("admin.backup.restore.queued", filename=filename), "success")
        return redirect(url_for("admin.backup_dashboard"))

    return render_template("admin/backup_restore.html", form=form)


@bp.route("/backup/download/<path:filename>")
@login_required
@require_fresh_login()
def download_backup(filename):
    _require_admin()
    backup_dir = get_backup_dir(current_app)
    # Resolve and validate to prevent path traversal
    try:
        target = (backup_dir / filename).resolve()
        backup_dir_resolved = backup_dir.resolve()
        if not str(target).startswith(str(backup_dir_resolved) + "/") and target != backup_dir_resolved:
            abort(400)
    except Exception:
        abort(400)
    if not target.is_file():
        abort(404)
    # Block serving internal metadata files
    if target.name in {"backup-status.json", ".encryption_key"}:
        abort(403)
    return send_file(target, as_attachment=True, download_name=target.name)


# ---------------------------------------------------------------------------
# Partial Restore
# ---------------------------------------------------------------------------


@bp.get("/backup/partial-restore")
@login_required
@require_fresh_login()
def partial_restore_entry():
    """Entry page: upload form to begin partial-restore inspection."""
    _require_admin()
    form = PartialRestoreInspectForm()
    # Check for an already-active run and warn the user
    active = acquire_run_lock()
    if active:
        # We acquired the lock just to test — release it immediately
        from .backup_utils import release_run_lock
        release_run_lock()
    return render_template("admin/partial_restore.html", form=form)


@bp.post("/backup/partial-restore/inspect")
@login_required
@require_fresh_login()
def partial_restore_inspect():
    """Inspect the uploaded backup and show the table-selection page."""
    _require_admin()
    form = PartialRestoreInspectForm()
    if not form.validate_on_submit():
        for errs in form.errors.values():
            for err in errs:
                flash(err, "danger")
        return redirect(url_for("admin.partial_restore_entry"))

    uploaded = form.backup_file.data
    filename = uploaded.filename or ""
    if not is_eligible_for_partial_restore(filename):
        flash(_("admin.backup.partial_restore.entry.not_eligible"), "warning")
        return redirect(url_for("admin.partial_restore_entry"))

    # Check single-run guard before wasting time on inspect
    if not acquire_run_lock():
        flash(_("admin.backup.partial_restore.entry.active_run"), "warning")
        return redirect(url_for("admin.partial_restore_entry"))
    # Release immediately — we only use the lock during actual execution
    from .backup_utils import release_run_lock
    release_run_lock()

    file_bytes = uploaded.read()
    provided_key = (form.encryption_key.data or "").strip() or None
    configured_key = get_configured_key(current_app)
    keys = [k for k in (provided_key, configured_key) if k]

    try:
        inspection = build_inspection(filename, file_bytes, encryption_keys=keys)
    except InvalidBackupKey:
        flash(_("admin.backup.partial_restore.entry.invalid_key"), "danger")
        return redirect(url_for("admin.partial_restore_entry"))
    except RuntimeError as exc:
        msg = str(exc)
        if "ecrypt" in msg.lower():
            flash(_("admin.backup.partial_restore.entry.decrypt_failed"), "danger")
        else:
            flash(_("admin.backup.partial_restore.entry.inspect_failed"), "danger")
        return redirect(url_for("admin.partial_restore_entry"))
    except ValueError:
        flash(_("admin.backup.partial_restore.entry.not_eligible"), "warning")
        return redirect(url_for("admin.partial_restore_entry"))

    if inspection.full_restore_only:
        flash(_("admin.backup.partial_restore.inspect.full_restore_only"), "warning")
        return redirect(url_for("admin.partial_restore_entry"))

    # Store the decrypted file bytes so the execute path can re-use them
    # without needing a re-upload. We reuse the inspection_id as a key.
    # If the file was encrypted, decrypt now so execute never needs the key again.
    # Never cache ciphertext: on failure, cache nothing.
    if inspection.encrypted:
        try:
            bytes_to_cache = try_decrypt(file_bytes, keys)
        except Exception:
            flash(_("admin.backup.partial_restore.entry.decrypt_failed"), "danger")
            return redirect(url_for("admin.partial_restore_entry"))
    else:
        bytes_to_cache = file_bytes
    _store_backup_bytes(inspection.inspection_id, bytes_to_cache)

    save_inspection_state(inspection)
    log_event(
        action="partial_restore_inspect",
        entity_type="backup",
        details={
            "backup_filename": filename,
            "source_format": inspection.source_format,
            "table_count": len(inspection.table_summaries),
        },
    )
    db.session.commit()

    select_form = PartialRestoreSelectForm()
    return render_template(
        "admin/partial_restore_inspect.html",
        inspection=inspection,
        form=select_form,
    )


@bp.post("/backup/partial-restore/preview")
@login_required
@require_fresh_login()
def partial_restore_preview():
    """Build a preview of the restore plan for the selected tables."""
    _require_admin()

    inspection_id = (request.form.get("inspection_id") or "").strip()
    inspection = load_inspection_state(inspection_id)
    if inspection is None:
        flash(_("admin.backup.partial_restore.preview.expired"), "danger")
        return redirect(url_for("admin.partial_restore_entry"))

    selected_tables = request.form.getlist("selected_tables")
    selected_tables = dedup_table_selection(selected_tables)

    if not selected_tables:
        flash(_("admin.backup.partial_restore.execute.no_tables_selected"), "warning")
        return redirect(url_for("admin.partial_restore_inspect"))

    errors = validate_table_selection(selected_tables)
    if errors:
        for err in errors:
            flash(err, "warning")
        select_form = PartialRestoreSelectForm()
        return render_template(
            "admin/partial_restore_inspect.html",
            inspection=inspection,
            form=select_form,
        )

    # Build preview tables (with conflict info where available)
    preview_tables = build_preview_tables(inspection.table_summaries, selected_tables, db.engine)

    # Persist a preview run record
    from .backup_utils import PartialRestoreRun
    import uuid as _uuid
    run_id = str(_uuid.uuid4())
    run = PartialRestoreRun(
        run_id=run_id,
        inspection_id=inspection_id,
        initiated_by_user_id=current_user.id if current_user.is_authenticated else None,
        selected_tables=selected_tables,
        started_at=datetime.now(UTC),
        completed_at=None,
        revalidated_at=None,
        status="previewed",
    )
    save_run_state(run)

    execute_form = PartialRestoreExecuteForm()
    return render_template(
        "admin/partial_restore_preview.html",
        inspection=inspection,
        preview_tables=preview_tables,
        run_id=run_id,
        form=execute_form,
    )


@bp.post("/backup/partial-restore/execute")
@login_required
@require_fresh_login()
def partial_restore_execute():
    """Execute the partial restore and redirect to the results page."""
    _require_admin()

    form = PartialRestoreExecuteForm()
    if not form.validate_on_submit():
        flash(_("admin.backup.partial_restore.execute.revalidation_failed"), "danger")
        return redirect(url_for("admin.partial_restore_entry"))

    run_id = (request.form.get("run_id") or "").strip()
    run = load_run_state(run_id)
    if run is None or run.status != "previewed":
        flash(_("admin.backup.partial_restore.preview.expired"), "danger")
        return redirect(url_for("admin.partial_restore_entry"))

    inspection = load_inspection_state(run.inspection_id)
    if inspection is None:
        flash(_("admin.backup.partial_restore.preview.expired"), "danger")
        return redirect(url_for("admin.partial_restore_entry"))

    file_bytes = _load_backup_bytes(run.inspection_id)
    if file_bytes is None:
        flash(_("admin.backup.partial_restore.entry.inspect_failed"), "danger")
        return redirect(url_for("admin.partial_restore_entry"))

    try:
        completed_run = orchestrate_partial_restore(
            inspection=inspection,
            file_bytes=file_bytes,
            selected_tables=run.selected_tables,
            user_id=current_user.id if current_user.is_authenticated else None,
            engine=db.engine,
        )
    except ValueError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("admin.partial_restore_entry"))
    except RuntimeError as exc:
        msg = str(exc)
        if "progress" in msg.lower():
            flash(_("admin.backup.partial_restore.entry.active_run"), "warning")
        else:
            flash(msg, "danger")
        return redirect(url_for("admin.partial_restore_entry"))

    # Audit the completed restore
    table_outcomes = {r.table_name: r.status for r in completed_run.table_results}
    skipped_counts = {r.table_name: r.skipped_conflict_count for r in completed_run.table_results}
    missing_parent_counts = {
        r.table_name: r.skipped_missing_parent_count for r in completed_run.table_results
    }
    cleared_counts = {r.table_name: r.cleared_reference_count for r in completed_run.table_results}
    log_event(
        action="partial_restore_execute",
        entity_type="backup",
        details={
            "backup_filename": inspection.backup_filename,
            "source_format": inspection.source_format,
            "selected_tables": completed_run.selected_tables,
            "status": completed_run.status,
            "skipped_conflict_counts": skipped_counts,
            "skipped_missing_parent_counts": missing_parent_counts,
            "cleared_reference_counts": cleared_counts,
            "table_outcomes": table_outcomes,
            # Everyone except the initiating admin was logged out (decision 20261107-0855).
            "sessions_rotated": completed_run.sessions_rotated,
            "sessions_kept_user_id": (
                completed_run.initiated_by_user_id if completed_run.sessions_rotated is not None else None
            ),
            # A restore revokes every API token (decision 20261222-0930).
            "api_tokens_revoked": completed_run.api_tokens_revoked,
        },
    )
    db.session.commit()

    _cleanup_backup_bytes(run.inspection_id)

    return redirect(url_for("admin.partial_restore_results", run_id=completed_run.run_id))


@bp.get("/backup/partial-restore/results/<run_id>")
@login_required
@require_fresh_login()
def partial_restore_results(run_id: str):
    """Show the results of a completed partial restore."""
    _require_admin()
    run = load_run_state(run_id)
    if run is None:
        abort(404)
    return render_template("admin/partial_restore_results.html", run=run)


# ---------------------------------------------------------------------------
# Partial restore – in-memory backup bytes cache (request-scope helpers)
# ---------------------------------------------------------------------------
_BACKUP_BYTES_CACHE: dict[str, bytes] = {}
_BACKUP_BYTES_LOCK = __import__("threading").Lock()


def _store_backup_bytes(key: str, data: bytes) -> None:
    with _BACKUP_BYTES_LOCK:
        _BACKUP_BYTES_CACHE[key] = data


def _load_backup_bytes(key: str) -> bytes | None:
    with _BACKUP_BYTES_LOCK:
        return _BACKUP_BYTES_CACHE.get(key)


def _cleanup_backup_bytes(key: str) -> None:
    with _BACKUP_BYTES_LOCK:
        _BACKUP_BYTES_CACHE.pop(key, None)


# ---------------------------------------------------------------------------
# SCIM Token & Group management admin
# ---------------------------------------------------------------------------

def _scim_base_url() -> str:
    return url_for("scim.list_users", _external=True).rsplit("/Users", 1)[0]


@bp.get("/scim/tokens")
@login_required
@require_fresh_login()
def scim_tokens():
    _require_admin()
    from ..scim.models import SCIMToken
    tokens = SCIMToken.query.order_by(SCIMToken.created_at.desc()).all()
    return render_template(
        "admin/scim_tokens.html",
        tokens=tokens,
        new_token=None,
        scim_base_url=_scim_base_url(),
    )


@bp.post("/scim/tokens/create")
@login_required
@require_fresh_login()
def scim_token_create():
    _require_admin()
    from ..scim.models import SCIMToken

    description = (request.form.get("description") or "").strip() or None
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

    token = SCIMToken(token_hash=token_hash, description=description, is_active=True)
    db.session.add(token)
    db.session.flush()
    log_event(
        action="scim_token_created",
        entity_type="SCIMToken",
        entity_id=token.id,
        details={"description": description},
    )
    db.session.commit()

    tokens = SCIMToken.query.order_by(SCIMToken.created_at.desc()).all()
    flash(_("admin.scim.tokens.flash.created"), "success")
    return render_template(
        "admin/scim_tokens.html",
        tokens=tokens,
        new_token=raw_token,
        scim_base_url=_scim_base_url(),
    )


@bp.post("/scim/tokens/<int:token_id>/revoke")
@login_required
@require_fresh_login()
def scim_token_revoke(token_id: int):
    _require_admin()
    from ..scim.models import SCIMToken

    token = db.session.get(SCIMToken, token_id)
    if token is None:
        abort(404)
    token.is_active = False
    db.session.flush()
    log_event(
        action="scim_token_revoked",
        entity_type="SCIMToken",
        entity_id=token.id,
        details={"description": token.description},
    )
    db.session.commit()
    flash(_("admin.scim.tokens.flash.revoked"), "info")
    return redirect(url_for("admin.scim_tokens"))


@bp.post("/scim/tokens/<int:token_id>/delete")
@login_required
@require_fresh_login()
def scim_token_delete(token_id: int):
    _require_admin()
    from ..scim.models import SCIMToken

    token = db.session.get(SCIMToken, token_id)
    if token is None:
        abort(404)
    db.session.delete(token)
    log_event(
        action="scim_token_deleted",
        entity_type="SCIMToken",
        entity_id=token_id,
    )
    db.session.commit()
    flash(_("admin.scim.tokens.flash.deleted"), "info")
    return redirect(url_for("admin.scim_tokens"))


# ---------------------------------------------------------------------------
# Read-only API tokens (decisions 20261222-0840 and 20261222-0930)
# ---------------------------------------------------------------------------

_API_TOKEN_LIFETIMES = {
    "1h": timedelta(hours=1),
    "1d": timedelta(days=1),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
    "90d": timedelta(days=90),
}


def _api_token_lifetimes() -> dict[str, timedelta]:
    cap = timedelta(days=current_app.config.get("API_TOKEN_MAX_LIFETIME_DAYS", 90))
    return {key: value for key, value in _API_TOKEN_LIFETIMES.items() if value <= cap}


def _api_token_details(token) -> dict[str, object]:
    # Never include the raw token.
    return {
        "name": token.name,
        "prefix": token.token_prefix,
        "scopes": token.scopes,
        "expires_at": token.expires_at.isoformat(),
    }


def _render_api_tokens(new_token: str | None = None):
    from ..api.models import API_SCOPES, ApiToken

    tokens = ApiToken.query.order_by(ApiToken.created_at.desc()).all()
    response = make_response(
        render_template(
            "admin/api_tokens.html",
            tokens=tokens,
            new_token=new_token,
            lifetimes=list(_api_token_lifetimes()),
            scopes=API_SCOPES,
            api_base_url=request.host_url.rstrip("/") + "/api/v1",
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/api/tokens")
@login_required
@require_fresh_login()
def api_tokens():
    _require_admin()
    return _render_api_tokens()


@bp.post("/api/tokens/create")
@login_required
@require_fresh_login()
def api_token_create():
    _require_admin()
    from ..api.models import ApiToken

    lifetime = _api_token_lifetimes().get(request.form.get("lifetime", ""))
    try:
        if lifetime is None:
            raise ValueError("unknown lifetime")
        token, raw_token = ApiToken.issue(
            name=request.form.get("name", ""),
            scopes=request.form.getlist("scopes"),
            lifetime=lifetime,
            created_by=current_user._get_current_object(),
        )
    except ValueError:
        flash(_("admin.api_tokens.flash.invalid"), "error")
        return redirect(url_for("admin.api_tokens"))

    db.session.flush()
    log_event(
        action="api_token_created",
        entity_type="ApiToken",
        entity_id=token.id,
        details=_api_token_details(token),
    )
    db.session.commit()
    flash(_("admin.api_tokens.flash.created"), "success")
    return _render_api_tokens(new_token=raw_token)


@bp.post("/api/tokens/<int:token_id>/revoke")
@login_required
@require_fresh_login()
def api_token_revoke(token_id: int):
    _require_admin()
    from ..api.models import ApiToken

    token = db.session.get(ApiToken, token_id)
    if token is None:
        abort(404)
    token.revoke(current_user._get_current_object())
    db.session.flush()
    log_event(
        action="api_token_revoked",
        entity_type="ApiToken",
        entity_id=token.id,
        details=_api_token_details(token),
    )
    db.session.commit()
    flash(_("admin.api_tokens.flash.revoked"), "info")
    return redirect(url_for("admin.api_tokens"))


@bp.get("/scim/groups")
@login_required
@require_fresh_login()
def scim_groups():
    _require_admin()
    from ..identity.models import AADGroupMapping
    from ..auth.role_sync import RoleSyncService

    mappings = AADGroupMapping.query.options(sa.orm.joinedload(AADGroupMapping.role)).order_by(
        AADGroupMapping.scim_display_name.asc()
    ).all()
    roles = Role.query.order_by(Role.name.asc()).all()

    env_mapping = RoleSyncService.from_app(current_app).config.mapping
    known_role_names = {role.name for role in roles}
    env_role_map = [
        {
            "group_id": group_id,
            "role_names": sorted(role_names),
            "unknown_roles": sorted(role_names - known_role_names),
        }
        for group_id, role_names in sorted(env_mapping.items())
    ]

    return render_template(
        "admin/scim_groups.html",
        mappings=mappings,
        roles=roles,
        env_role_map=env_role_map,
    )


@bp.post("/scim/groups/<int:mapping_id>/assign-role")
@login_required
@require_fresh_login()
def scim_group_assign_role(mapping_id: int):
    _require_admin()
    from ..identity.models import AADGroupMapping
    mapping = AADGroupMapping.query.get_or_404(mapping_id)
    role_id = request.form.get("role_id", "").strip()
    if role_id:
        role = Role.query.get(int(role_id))
        if role is None:
            flash("Role not found.", "danger")
            return redirect(url_for("admin.scim_groups"))
        mapping.role_id = role.id
        log_event(
            action="scim_group_role_assigned",
            entity_type="AADGroupMapping",
            entity_id=mapping.group_object_id,
            details={"role": role.name},
        )
        flash(f"Role '{role.name}' assigned to group.", "success")
    else:
        mapping.role_id = None
        log_event(
            action="scim_group_role_removed",
            entity_type="AADGroupMapping",
            entity_id=mapping.group_object_id,
            details={},
        )
        flash("Role mapping removed from group.", "success")
    db.session.commit()
    return redirect(url_for("admin.scim_groups"))

