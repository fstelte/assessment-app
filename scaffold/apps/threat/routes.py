"""Routes for the threat modeling module."""

from __future__ import annotations

from datetime import UTC, datetime

import sqlalchemy as sa
from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from ...core.audit import log_event
from ...core.i18n import gettext as _
from ...core.pdf_export import html_to_pdf_bytes, render_export_template
from ...extensions import db
from ..bia.models import Component as BiaComponent, ContextScope
from ..csa.models import Control
from ..csa.services import control_effect
from ..identity.models import ROLE_ADMIN, ROLE_ASSESSMENT_MANAGER
from ..risk.services import impact_area_choices
from .forms import (
    ThreatLibraryEntryForm,
    ThreatMitigationActionForm,
    ThreatModelAssetForm,
    ThreatModelForm,
    ThreatProductForm,
    ThreatScenarioForm,
    PastaStageForm,
    PastaFindingForm,
    PastaRiskConclusionForm,
)
from .models import (
    AssetType,
    MitigationStatus,
    Methodology,
    PastaFinding,
    PastaFindingStatus,
    PastaFindingThreatScenarioLink,
    PastaStageRecord,
    PastaStageStatus,
    PastaPublicationState,
    PastaRiskConclusion,
    PASTA_STAGE_CODES,
    PASTA_STAGE_DEFAULT_FINDING_TYPE,
    PASTA_STAGE_GUIDANCE,
    PASTA_THREAT_FINDING_TYPES,
    RiskLevel,
    ScenarioStatus,
    StrideCategory,
    ThreatFramework,
    ThreatLibraryEntry,
    ThreatMitigationAction,
    ThreatModel,
    ThreatModelAsset,
    ThreatProduct,
    ThreatScenario,
    TreatmentOption,
)
from .services import apply_control_residual, apply_residual_risk_score, apply_risk_score, export_scenarios_csv, set_scenario_assets, set_scenario_stride_categories, sync_scenario_to_risk, user_choices, initialize_pasta_stages, evaluate_stage_progression, trigger_revalidation_for_stage, bootstrap_pasta_from_stride, export_pasta_findings_csv, apply_pasta_conclusion_scores, publish_pasta_conclusion_to_risk, export_pasta_findings_csv_with_scores
from ..ssp.services import sync_mitigation_to_poam, sync_scenario_controls_to_ssp

bp = Blueprint(
    "threat",
    __name__,
    url_prefix="/threat",
    template_folder="templates",
)


def _require_access() -> None:
    if not current_user.is_authenticated:
        abort(403)


def _require_edit_access() -> None:
    """Require admin or assessment manager role to make changes."""
    if not current_user.is_authenticated:
        abort(403)
    if not (
        current_user.has_role(ROLE_ADMIN)
        or current_user.has_role(ROLE_ASSESSMENT_MANAGER)
    ):
        abort(403)


def _get_model_or_404(model_id: int) -> ThreatModel:
    return ThreatModel.query.get_or_404(model_id)


def _configure_scenario_form(form: ThreatScenarioForm, threat_model: ThreatModel) -> None:
    asset_choices = [("", "— none —")] + [
        (str(a.id), a.name) for a in threat_model.assets
    ]
    form.asset_id.choices = asset_choices
    form.asset_ids.choices = [(str(a.id), a.name) for a in threat_model.assets]
    form.owner_id.choices = user_choices()
    form.impact_areas.choices = impact_area_choices()
    controls = Control.query.order_by(Control.domain).all()
    form.csa_control_ids.choices = [(str(c.id), f"{c.domain}") for c in controls]
    # Shown as a CSF badge next to each picker option.
    form.csa_control_ids.function_by_id = {str(c.id): c.function for c in controls}


def _form_control_effect(form: ThreatScenarioForm):
    """Effect of the controls currently selected on the form (for the breakdown panel)."""

    selected_ids = [int(v) for v in (form.csa_control_ids.data or []) if str(v).isdigit()]
    controls = Control.query.filter(Control.id.in_(selected_ids)).all() if selected_ids else []
    return control_effect(controls)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


@bp.route("/")
@login_required
def dashboard():
    _require_access()
    models = (
        ThreatModel.query.filter_by(is_archived=False)
        .options(sa.orm.selectinload(ThreatModel.scenarios))
        .order_by(ThreatModel.created_at.desc())
        .all()
    )
    # Aggregated cross-model stats
    stats = {
        "total": db.session.query(sa.func.count(ThreatScenario.id))
            .filter(ThreatScenario.is_archived == False)  # noqa: E712
            .scalar() or 0,
        "by_level": db.session.query(ThreatScenario.risk_level, sa.func.count(ThreatScenario.id))
            .filter(ThreatScenario.is_archived == False)  # noqa: E712
            .group_by(ThreatScenario.risk_level)
            .all(),
        "by_status": db.session.query(ThreatScenario.status, sa.func.count(ThreatScenario.id))
            .filter(ThreatScenario.is_archived == False)  # noqa: E712
            .group_by(ThreatScenario.status)
            .all(),
        "open_critical": db.session.query(sa.func.count(ThreatScenario.id))
            .filter(
                ThreatScenario.is_archived == False,  # noqa: E712
                ThreatScenario.risk_level == RiskLevel.CRITICAL,
                ThreatScenario.status != ScenarioStatus.CLOSED,
            )
            .scalar() or 0,
    }
    all_scenarios = (
        ThreatScenario.query
        .filter(ThreatScenario.is_archived == False)  # noqa: E712
        .options(
            sa.orm.joinedload(ThreatScenario.threat_model),
            sa.orm.joinedload(ThreatScenario.asset),
            sa.orm.selectinload(ThreatScenario.stride_category_links),
            sa.orm.selectinload(ThreatScenario.assigned_assets),
        )
        .order_by(ThreatScenario.risk_score.desc())
        .limit(100)
        .all()
    )
    return render_template(
        "threat/dashboard.html",
        models=models,
        stats=stats,
        all_scenarios=all_scenarios,
        RiskLevel=RiskLevel,
        ScenarioStatus=ScenarioStatus,
    )


# ---------------------------------------------------------------------------
# ThreatModel CRUD
# ---------------------------------------------------------------------------


def _bia_choices() -> list[tuple[str, str]]:
    """Return (id, name) choices for active BIAs, prefixed with a blank option."""
    scopes = (
        ContextScope.query.filter_by(is_archived=False)
        .order_by(ContextScope.name)
        .all()
    )
    return [("" , "— standalone (no BIA) —")] + [(str(s.id), s.name) for s in scopes]


@bp.route("/new", methods=["GET", "POST"])
@login_required
def model_new():
    _require_edit_access()
    form = ThreatModelForm()
    form.bia_id.choices = _bia_choices()
    if form.validate_on_submit():
        bia_id = form.bia_id.data
        methodology = form.methodology.data or Methodology.STRIDE.value
        model = ThreatModel(
            title=(form.title.data or "").strip(),
            description=form.description.data,
            scope=form.scope.data,
            owner_id=current_user.id,
            context_scope_id=int(bia_id) if bia_id else None,
            methodology=methodology,
        )
        db.session.add(model)
        db.session.flush()
        # ------------------------------------------------------------------
        # If a BIA was selected, pre-populate assets from its components.
        # ------------------------------------------------------------------
        if bia_id:
            components = (
                BiaComponent.query
                .filter_by(context_scope_id=int(bia_id))
                .order_by(BiaComponent.name)
                .all()
            )
            for idx, comp in enumerate(components):
                asset = ThreatModelAsset(
                    threat_model_id=model.id,
                    name=comp.name,
                    asset_type=AssetType.COMPONENT,
                    description=comp.description or "",
                    order=idx,
                )
                db.session.add(asset)
        # ------------------------------------------------------------------
        # If PASTA methodology, initialize the seven stage records.
        # ------------------------------------------------------------------
        if methodology == Methodology.PASTA.value:
            initialize_pasta_stages(model)
        log_event(
            action="threat_model_created",
            entity_type="threat_model",
            entity_id=model.id,
            details={"title": model.title, "methodology": methodology, "bia_id": bia_id or None},
        )
        db.session.commit()
        flash(_("threat.flash.created"), "success")
        return redirect(url_for("threat.model_detail", model_id=model.id))
    return render_template("threat/model_form.html", form=form, model=None)


@bp.route("/<int:model_id>")
@login_required
def model_detail(model_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    if model.is_pasta:
        return render_template(
            "threat/model_detail.html",
            model=model,
            pasta_stages=model.pasta_stages,
            PastaStageStatus=PastaStageStatus,
            PastaPublicationState=PastaPublicationState,
            PASTA_THREAT_FINDING_TYPES=PASTA_THREAT_FINDING_TYPES,
            PASTA_STAGE_GUIDANCE=PASTA_STAGE_GUIDANCE,
        )
    scenarios_by_category: dict[str, list[ThreatScenario]] = {}
    for cat in StrideCategory:
        scenarios_by_category[cat.value] = [
            s for s in model.scenarios
            if (
                any(link.stride_category == cat.value for link in s.stride_category_links)
                or (not s.stride_category_links and s.stride_category == cat)
            )
        ]
    return render_template(
        "threat/model_detail.html",
        model=model,
        scenarios_by_category=scenarios_by_category,
        StrideCategory=StrideCategory,
        RiskLevel=RiskLevel,
        ScenarioStatus=ScenarioStatus,
    )


@bp.route("/<int:model_id>/edit", methods=["GET", "POST"])
@login_required
def model_edit(model_id: int):
    _require_edit_access()
    model = _get_model_or_404(model_id)
    form = ThreatModelForm(obj=model)
    form.bia_id.choices = _bia_choices()
    if form.validate_on_submit():
        model.title = (form.title.data or "").strip()
        model.description = form.description.data
        model.scope = form.scope.data
        bia_id = form.bia_id.data
        model.context_scope_id = int(bia_id) if bia_id else None
        log_event(
            action="threat_model_updated",
            entity_type="threat_model",
            entity_id=model.id,
            details={"title": model.title},
        )
        db.session.commit()
        flash(_("threat.flash.updated"), "success")
        return redirect(url_for("threat.model_detail", model_id=model.id))
    # Pre-select the saved BIA scope on GET
    if request.method == "GET" and model.context_scope_id:
        form.bia_id.data = str(model.context_scope_id)
    return render_template("threat/model_form.html", form=form, model=model)


@bp.route("/<int:model_id>/archive", methods=["POST"])
@login_required
def model_archive(model_id: int):
    _require_edit_access()
    model = _get_model_or_404(model_id)
    model.is_archived = not model.is_archived
    model.archived_at = datetime.now(UTC) if model.is_archived else None
    log_event(
        action="threat_model_archived" if model.is_archived else "threat_model_unarchived",
        entity_type="threat_model",
        entity_id=model.id,
        details={"title": model.title},
    )
    db.session.commit()
    flash(_("threat.flash.archived") if model.is_archived else _("threat.flash.unarchived"), "info")
    return redirect(url_for("threat.dashboard"))


# ---------------------------------------------------------------------------
# PASTA workflow routes
# ---------------------------------------------------------------------------


def _get_pasta_stage_or_404(model: ThreatModel, stage_code: str) -> PastaStageRecord:
    stage = next(
        (s for s in model.pasta_stages if s.stage_code == stage_code),
        None,
    )
    if stage is None:
        abort(404)
    return stage


@bp.route("/<int:source_model_id>/bootstrap-pasta", methods=["POST"])
@login_required
def pasta_bootstrap(source_model_id: int):
    """Create a new PASTA model bootstrapped from an existing STRIDE-LM model."""
    _require_edit_access()
    source = _get_model_or_404(source_model_id)
    if source.is_archived:
        abort(404)
    new_model = bootstrap_pasta_from_stride(source, current_user)
    db.session.flush()
    log_event(
        action="pasta_model_bootstrapped",
        entity_type="threat_model",
        entity_id=new_model.id,
        details={"source_model_id": source.id, "new_model_id": new_model.id},
    )
    db.session.commit()
    flash(_("threat.pasta.flash.bootstrap_created"), "success")
    return redirect(url_for("threat.model_detail", model_id=new_model.id))


@bp.route("/<int:model_id>/pasta/stages/<stage_code>", methods=["GET", "POST"])
@login_required
def pasta_stage_edit(model_id: int, stage_code: str):
    """Edit a PASTA stage summary and findings."""
    _require_edit_access()
    model = _get_model_or_404(model_id)
    if not model.is_pasta:
        abort(404)
    if stage_code not in PASTA_STAGE_CODES:
        abort(404)
    stage = _get_pasta_stage_or_404(model, stage_code)
    if stage.status == PastaStageStatus.LOCKED:
        flash(_("threat.pasta.locked_notice"), "warning")
        return redirect(url_for("threat.model_detail", model_id=model.id))

    form = PastaStageForm(obj=stage)
    if form.validate_on_submit():
        old_summary = stage.summary or ""
        old_notes = stage.completion_notes or ""
        stage.summary = form.summary.data
        stage.completion_notes = form.completion_notes.data
        content_changed = (
            stage.summary != old_summary or stage.completion_notes != old_notes
        )
        if content_changed:
            trigger_revalidation_for_stage(model, stage_code)
        evaluate_stage_progression(model)
        log_event(
            action="pasta_stage_saved",
            entity_type="pasta_stage_record",
            entity_id=stage.id,
            details={
                "model_id": model.id,
                "stage_code": stage_code,
                "status": stage.status.value,
            },
        )
        db.session.commit()
        if stage.status == PastaStageStatus.COMPLETED:
            flash(_("threat.pasta.flash.stage_completed"), "success")
        else:
            flash(_("threat.pasta.flash.stage_saved"), "success")
        return redirect(url_for("threat.model_detail", model_id=model.id))
    return render_template(
        "threat/pasta_stage_form.html",
        form=form,
        model=model,
        stage=stage,
        stage_guidance=PASTA_STAGE_GUIDANCE.get(stage_code, {}),
    )


@bp.route("/<int:model_id>/pasta/stages/<stage_code>/findings", methods=["POST"])
@login_required
def pasta_finding_create(model_id: int, stage_code: str):
    """Create a new PASTA finding within a stage."""
    _require_edit_access()
    model = _get_model_or_404(model_id)
    if not model.is_pasta:
        abort(404)
    stage = _get_pasta_stage_or_404(model, stage_code)
    if stage.status == PastaStageStatus.LOCKED:
        abort(403)

    from .models import PastaFindingType

    form = PastaFindingForm()
    form.asset_ids.choices = [(str(a.id), a.name) for a in model.assets]
    if form.validate_on_submit():
        finding = PastaFinding(
            stage_record_id=stage.id,
            finding_type=PastaFindingType(form.finding_type.data),
            title=(form.title.data or "").strip(),
            description=form.description.data,
            evidence=form.evidence.data,
            priority=form.priority.data or None,
            status=PastaFindingStatus.CURRENT,
            created_by_id=current_user.id,
            updated_by_id=current_user.id,
        )
        db.session.add(finding)
        db.session.flush()
        # Asset links
        for asset_id_str in (form.asset_ids.data or []):
            from .models import PastaFindingAssetLink
            db.session.add(PastaFindingAssetLink(
                finding_id=finding.id,
                asset_id=int(asset_id_str),
            ))
        # STRIDE-LM links
        for cat_val in (form.stride_category_values.data or []):
            from .models import PastaFindingStrideCategoryLink, StrideCategory as SC
            valid_vals = {c.value for c in SC}
            if cat_val in valid_vals:
                db.session.add(PastaFindingStrideCategoryLink(
                    finding_id=finding.id,
                    stride_category=cat_val,
                ))
        trigger_revalidation_for_stage(model, stage_code)
        evaluate_stage_progression(model)
        log_event(
            action="pasta_finding_created",
            entity_type="pasta_finding",
            entity_id=finding.id,
            details={"model_id": model.id, "stage_code": stage_code, "title": finding.title},
        )
        db.session.commit()
        flash(_("threat.pasta.flash.finding_created"), "success")
    return redirect(url_for("threat.pasta_stage_edit", model_id=model.id, stage_code=stage_code))


@bp.route("/<int:model_id>/pasta/findings/<int:finding_id>/edit", methods=["GET", "POST"])
@login_required
def pasta_finding_edit(model_id: int, finding_id: int):
    """Edit an existing PASTA finding."""
    _require_edit_access()
    model = _get_model_or_404(model_id)
    if not model.is_pasta:
        abort(404)
    finding = PastaFinding.query.get_or_404(finding_id)
    if finding.stage_record.threat_model_id != model.id:
        abort(403)

    from .models import PastaFindingType, PastaFindingAssetLink, PastaFindingStrideCategoryLink

    form = PastaFindingForm(obj=finding)
    form.asset_ids.choices = [(str(a.id), a.name) for a in model.assets]
    if request.method == "GET":
        form.finding_type.data = finding.finding_type.value
        form.asset_ids.data = [str(link.asset_id) for link in finding.asset_links]
        form.stride_category_values.data = [link.stride_category for link in finding.stride_links]
        form.priority.data = finding.priority or ""

    if form.validate_on_submit():
        stage_code = finding.stage_record.stage_code
        finding.finding_type = PastaFindingType(form.finding_type.data)
        finding.title = (form.title.data or "").strip()
        finding.description = form.description.data
        finding.evidence = form.evidence.data
        finding.priority = form.priority.data or None
        finding.updated_by_id = current_user.id

        # Replace asset links
        for link in list(finding.asset_links):
            db.session.delete(link)
        db.session.flush()
        for asset_id_str in (form.asset_ids.data or []):
            db.session.add(PastaFindingAssetLink(finding_id=finding.id, asset_id=int(asset_id_str)))

        # Replace STRIDE links
        for link in list(finding.stride_links):
            db.session.delete(link)
        db.session.flush()
        valid_vals = {c.value for c in StrideCategory}
        for cat_val in (form.stride_category_values.data or []):
            if cat_val in valid_vals:
                db.session.add(PastaFindingStrideCategoryLink(
                    finding_id=finding.id,
                    stride_category=cat_val,
                ))

        trigger_revalidation_for_stage(model, stage_code)
        evaluate_stage_progression(model)
        log_event(
            action="pasta_finding_updated",
            entity_type="pasta_finding",
            entity_id=finding.id,
            details={"model_id": model.id, "stage_code": stage_code, "title": finding.title},
        )
        db.session.commit()
        flash(_("threat.pasta.flash.finding_updated"), "success")
        return redirect(url_for("threat.pasta_stage_edit", model_id=model.id, stage_code=stage_code))
    return render_template(
        "threat/pasta_finding_form.html",
        form=form,
        model=model,
        finding=finding,
        stage=finding.stage_record,
    )


@bp.route("/<int:model_id>/pasta/findings/<int:finding_id>/delete", methods=["POST"])
@login_required
def pasta_finding_delete(model_id: int, finding_id: int):
    """Delete a PASTA finding."""
    _require_edit_access()
    model = _get_model_or_404(model_id)
    if not model.is_pasta:
        abort(404)
    finding = PastaFinding.query.get_or_404(finding_id)
    if finding.stage_record.threat_model_id != model.id:
        abort(403)
    stage_code = finding.stage_record.stage_code
    log_event(
        action="pasta_finding_deleted",
        entity_type="pasta_finding",
        entity_id=finding.id,
        details={"model_id": model.id, "stage_code": stage_code, "title": finding.title},
    )
    db.session.delete(finding)
    trigger_revalidation_for_stage(model, stage_code)
    evaluate_stage_progression(model)
    db.session.commit()
    flash(_("threat.pasta.flash.finding_deleted"), "info")
    return redirect(url_for("threat.pasta_stage_edit", model_id=model.id, stage_code=stage_code))


@bp.route("/<int:model_id>/pasta/findings/<int:finding_id>/generate-scenario", methods=["POST"])
@login_required
def pasta_finding_generate_scenario(model_id: int, finding_id: int):
    """Generate a standard ThreatScenario from a threat-oriented PASTA finding."""
    _require_edit_access()
    model = _get_model_or_404(model_id)
    if not model.is_pasta:
        abort(404)
    finding = PastaFinding.query.get_or_404(finding_id)
    if finding.stage_record.threat_model_id != model.id:
        abort(403)
    if not finding.is_threat_oriented:
        abort(400)

    scenario = ThreatScenario(
        threat_model_id=model.id,
        stride_category=StrideCategory.SPOOFING,  # default; user can edit after
        title=finding.title,
        description=finding.description or "",
        methodology="PASTA",
        status=ScenarioStatus.IDENTIFIED,
        likelihood=1,
        impact_score=1,
        risk_score=1,
    )
    from .services import apply_risk_score
    apply_risk_score(scenario)
    db.session.add(scenario)
    db.session.flush()
    link = PastaFindingThreatScenarioLink(
        finding_id=finding.id,
        scenario_id=scenario.id,
        link_type="generated",
    )
    db.session.add(link)
    log_event(
        action="pasta_scenario_generated",
        entity_type="pasta_finding",
        entity_id=finding.id,
        details={
            "model_id": model.id,
            "finding_id": finding.id,
            "scenario_id": scenario.id,
            "link_type": "generated",
        },
    )
    db.session.commit()
    flash(_("threat.pasta.flash.scenario_generated"), "success")
    return redirect(url_for("threat.model_detail", model_id=model.id))


@bp.route("/<int:model_id>/pasta/findings/<int:finding_id>/link-scenario", methods=["POST"])
@login_required
def pasta_finding_link_scenario(model_id: int, finding_id: int):
    """Link an existing ThreatScenario to a PASTA finding."""
    _require_edit_access()
    model = _get_model_or_404(model_id)
    if not model.is_pasta:
        abort(404)
    finding = PastaFinding.query.get_or_404(finding_id)
    if finding.stage_record.threat_model_id != model.id:
        abort(403)
    if not finding.is_threat_oriented:
        abort(400)

    scenario_id_str = request.form.get("scenario_id", "").strip()
    if not scenario_id_str or not scenario_id_str.isdigit():
        abort(400)
    scenario = ThreatScenario.query.get_or_404(int(scenario_id_str))
    if scenario.threat_model_id != model.id:
        abort(403)

    existing = PastaFindingThreatScenarioLink.query.filter_by(
        finding_id=finding.id,
        scenario_id=scenario.id,
    ).first()
    if not existing:
        link = PastaFindingThreatScenarioLink(
            finding_id=finding.id,
            scenario_id=scenario.id,
            link_type="linked",
        )
        db.session.add(link)
        log_event(
            action="pasta_scenario_linked",
            entity_type="pasta_finding",
            entity_id=finding.id,
            details={
                "model_id": model.id,
                "finding_id": finding.id,
                "scenario_id": scenario.id,
                "link_type": "linked",
            },
        )
        db.session.commit()
        flash(_("threat.pasta.flash.scenario_linked"), "success")
    return redirect(url_for("threat.model_detail", model_id=model.id))


# ---------------------------------------------------------------------------
# PASTA risk-conclusion scoring (T009, T014, T015, T016) – US1 + US2
# ---------------------------------------------------------------------------


@bp.route("/<int:model_id>/pasta/findings/<int:finding_id>/risk", methods=["GET", "POST"])
@login_required
def pasta_risk_conclusion_edit(model_id: int, finding_id: int):
    """GET/POST: Edit structured stage-seven likelihood, impact, and treatment scores."""
    _require_edit_access()
    model = _get_model_or_404(model_id)
    if not model.is_pasta:
        abort(404)
    finding = PastaFinding.query.get_or_404(finding_id)
    if finding.stage_record.threat_model_id != model.id:
        abort(403)
    from .models import PastaFindingType
    if finding.finding_type != PastaFindingType.RISK_CONCLUSION:
        abort(400)

    conclusion = finding.risk_conclusion
    if conclusion is None:
        conclusion = PastaRiskConclusion(finding_id=finding.id)
        db.session.add(conclusion)
        db.session.flush()

    form = PastaRiskConclusionForm(obj=conclusion)
    form.impact_areas.choices = impact_area_choices()
    # Prefill coerce-safe defaults for SelectField
    if request.method == "GET" and conclusion.likelihood_score:
        form.likelihood_score.data = conclusion.likelihood_score
    if request.method == "GET" and conclusion.impact_score:
        form.impact_score.data = conclusion.impact_score

    if form.validate_on_submit():
        conclusion.likelihood_score = form.likelihood_score.data
        conclusion.impact_score = form.impact_score.data
        conclusion.impact_areas = sorted(form.impact_areas.data)
        conclusion.treatment = form.treatment.data or "mitigate"
        conclusion.publication_notes = form.publication_notes.data
        apply_pasta_conclusion_scores(conclusion)
        # If previously published and scores changed, mark needs_revalidation
        if conclusion.publication_state == PastaPublicationState.PUBLISHED:
            conclusion.publication_state = PastaPublicationState.NEEDS_REVALIDATION
        log_event(
            action="pasta_risk_conclusion_scored",
            entity_type="pasta_risk_conclusion",
            entity_id=conclusion.id,
            details={
                "model_id": model.id,
                "finding_id": finding.id,
                "likelihood": conclusion.likelihood_score,
                "impact": conclusion.impact_score,
                "impact_areas": conclusion.impact_areas,
                "overall": conclusion.overall_score,
                "publication_state": conclusion.publication_state.value,
            },
        )
        db.session.commit()
        flash(_("threat.pasta.flash.risk_conclusion_scored"), "success")
        return redirect(url_for("threat.pasta_stage_edit", model_id=model.id, stage_code=finding.stage_record.stage_code))

    stage = finding.stage_record
    # Gather upstream evidence for carry-forward display (FR-005)
    upstream_findings: dict[str, list] = {}
    for s in model.pasta_stages:
        if s.stage_code == "risk_impact_analysis":
            break
        upstream_findings[s.stage_code] = [
            f for f in s.findings if f.status.value != "archived"
        ]

    return render_template(
        "threat/pasta_risk_conclusion_form.html",
        form=form,
        model=model,
        finding=finding,
        conclusion=conclusion,
        stage=stage,
        upstream_findings=upstream_findings,
        PastaPublicationState=PastaPublicationState,
    )


@bp.route("/<int:model_id>/pasta/findings/<int:finding_id>/publish-risk", methods=["POST"])
@login_required
def pasta_publish_risk(model_id: int, finding_id: int):
    """POST: Publish or republish a PASTA risk conclusion to the risk workspace."""
    _require_edit_access()
    model = _get_model_or_404(model_id)
    if not model.is_pasta:
        abort(404)
    finding = PastaFinding.query.get_or_404(finding_id)
    if finding.stage_record.threat_model_id != model.id:
        abort(403)
    from .models import PastaFindingType
    if finding.finding_type != PastaFindingType.RISK_CONCLUSION:
        abort(400)

    conclusion = finding.risk_conclusion
    if conclusion is None:
        flash(_("threat.pasta.flash.risk_conclusion_missing_scores"), "warning")
        return redirect(url_for("threat.pasta_stage_edit", model_id=model.id, stage_code=finding.stage_record.stage_code))

    try:
        publish_pasta_conclusion_to_risk(conclusion, current_user)
        was_republish = conclusion.published_risk_id is not None
        log_event(
            action="pasta_risk_conclusion_published",
            entity_type="pasta_risk_conclusion",
            entity_id=conclusion.id,
            details={
                "model_id": model.id,
                "finding_id": finding.id,
                "risk_id": conclusion.published_risk_id,
                "impact_areas": conclusion.impact_areas,
                "action": "republish" if was_republish else "publish",
            },
        )
        db.session.commit()
        flash(_("threat.pasta.flash.risk_conclusion_published"), "success")
    except ValueError:
        reasons = conclusion.blocked_reasons
        flash(_("threat.pasta.flash.risk_conclusion_publish_blocked"), "warning")
        for reason_key in reasons:
            flash(_(reason_key), "warning")

    return redirect(url_for("threat.model_detail", model_id=model.id))


@bp.route("/<int:model_id>/assets/new", methods=["GET", "POST"])
@login_required
def asset_new(model_id: int):
    _require_edit_access()
    model = _get_model_or_404(model_id)
    form = ThreatModelAssetForm()
    if form.validate_on_submit():
        asset = ThreatModelAsset(
            threat_model_id=model.id,
            name=(form.name.data or "").strip(),
            asset_type=AssetType(form.asset_type.data),
            description=form.description.data,
            order=form.order.data or 0,
        )
        db.session.add(asset)
        db.session.flush()
        log_event(
            action="threat_asset_created",
            entity_type="threat_model_asset",
            entity_id=asset.id,
            details={"name": asset.name, "model_id": model.id},
        )
        db.session.commit()
        flash(_("threat.flash.asset_created"), "success")
        return redirect(url_for("threat.model_detail", model_id=model.id))
    return render_template("threat/asset_form.html", form=form, model=model, asset=None)


@bp.route("/<int:model_id>/assets/<int:asset_id>/edit", methods=["GET", "POST"])
@login_required
def asset_edit(model_id: int, asset_id: int):
    _require_edit_access()
    model = _get_model_or_404(model_id)
    asset = ThreatModelAsset.query.get_or_404(asset_id)
    if asset.threat_model_id != model.id:
        abort(404)
    form = ThreatModelAssetForm(obj=asset)
    if form.validate_on_submit():
        asset.name = (form.name.data or "").strip()
        asset.asset_type = AssetType(form.asset_type.data)
        asset.description = form.description.data
        asset.order = form.order.data or 0
        log_event(
            action="threat_asset_updated",
            entity_type="threat_model_asset",
            entity_id=asset.id,
            details={"name": asset.name},
        )
        db.session.commit()
        flash(_("threat.flash.asset_updated"), "success")
        return redirect(url_for("threat.model_detail", model_id=model.id))
    return render_template("threat/asset_form.html", form=form, model=model, asset=asset)


@bp.route("/<int:model_id>/assets/<int:asset_id>/delete", methods=["POST"])
@login_required
def asset_delete(model_id: int, asset_id: int):
    _require_edit_access()
    model = _get_model_or_404(model_id)
    asset = ThreatModelAsset.query.get_or_404(asset_id)
    if asset.threat_model_id != model.id:
        abort(404)
    db.session.delete(asset)
    log_event(
        action="threat_asset_deleted",
        entity_type="threat_model_asset",
        entity_id=asset_id,
        details={"name": asset.name, "model_id": model.id},
    )
    db.session.commit()
    flash(_("threat.flash.asset_deleted"), "info")
    return redirect(url_for("threat.model_detail", model_id=model.id))


# ---------------------------------------------------------------------------
# Scenario CRUD
# ---------------------------------------------------------------------------


@bp.route("/<int:model_id>/scenarios/new", methods=["GET", "POST"])
@login_required
def scenario_new(model_id: int):
    _require_edit_access()
    model = _get_model_or_404(model_id)
    form = ThreatScenarioForm()
    _configure_scenario_form(form, model)
    if form.validate_on_submit():
        cia = _build_cia(form)
        stride_cat_value = form.stride_category.data or "spoofing"
        scenario = ThreatScenario(
            threat_model_id=model.id,
            asset_id=int(form.asset_id.data) if form.asset_id.data else None,
            stride_category=StrideCategory(stride_cat_value),
            title=(form.title.data or "").strip(),
            description=form.description.data,
            threat_actor=(form.threat_actor.data or "").strip() or None,
            attack_vector=form.attack_vector.data,
            preconditions=form.preconditions.data,
            impact_description=form.impact_description.data,
            affected_cia=cia or None,
            impact_areas=sorted(form.impact_areas.data or []),
            likelihood=int(form.likelihood.data),
            impact_score=int(form.impact_score.data),
            treatment=TreatmentOption(form.treatment.data) if form.treatment.data else None,
            residual_likelihood=int(form.residual_likelihood.data) if form.residual_likelihood.data else None,
            residual_impact=int(form.residual_impact.data) if form.residual_impact.data else None,
            status=ScenarioStatus(form.status.data),
            owner_id=int(form.owner_id.data) if form.owner_id.data else None,
            library_entry_id=int(form.library_entry_id.data) if form.library_entry_id.data else None,
            methodology=form.methodology.data or "STRIDE",
            pasta_stage=form.pasta_stage.data or None,
        )
        apply_risk_score(scenario)
        apply_residual_risk_score(scenario)
        _attach_controls(scenario, form)
        apply_control_residual(scenario)
        db.session.add(scenario)
        db.session.flush()

        # Plural asset assignments (US1)
        selected_asset_ids = [int(v) for v in (form.asset_ids.data or []) if v]
        if selected_asset_ids:
            set_scenario_assets(scenario, selected_asset_ids, model.assets)
        elif scenario.asset_id:
            # Backfill: map legacy scalar to plural relationship
            set_scenario_assets(scenario, [scenario.asset_id], model.assets)

        # Plural STRIDE-LM category assignments (US2 – STRIDE only)
        methodology = scenario.methodology or "STRIDE"
        selected_categories = form.stride_category_ids.data or []
        if methodology == "STRIDE" and selected_categories:
            set_scenario_stride_categories(scenario, selected_categories)
        elif methodology == "STRIDE" and stride_cat_value:
            # Backfill: map legacy scalar to plural relationship
            set_scenario_stride_categories(scenario, [stride_cat_value])

        sync_scenario_to_risk(scenario)
        sync_scenario_controls_to_ssp(scenario)
        _log_asset_audit(scenario, [], list(scenario.assigned_assets))
        _log_category_audit(scenario, [], list(scenario.stride_category_links))
        log_event(
            action="threat_scenario_created",
            entity_type="threat_scenario",
            entity_id=scenario.id,
            details={"title": scenario.title, "model_id": model.id},
        )
        db.session.commit()
        flash(_("threat.flash.scenario_created"), "success")
        return redirect(url_for("threat.model_detail", model_id=model.id))
    return render_template(
        "threat/scenario_form.html", form=form, model=model, scenario=None, effect=_form_control_effect(form)
    )


@bp.route("/<int:model_id>/scenarios/<int:scenario_id>")
@login_required
def scenario_detail(model_id: int, scenario_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    scenario = ThreatScenario.query.get_or_404(scenario_id)
    if scenario.threat_model_id != model.id:
        abort(404)
    return render_template(
        "threat/scenario_detail.html",
        model=model,
        scenario=scenario,
        RiskLevel=RiskLevel,
        ScenarioStatus=ScenarioStatus,
        effect=control_effect(scenario.controls),
    )


@bp.route("/<int:model_id>/scenarios/<int:scenario_id>/edit", methods=["GET", "POST"])
@login_required
def scenario_edit(model_id: int, scenario_id: int):
    _require_edit_access()
    model = _get_model_or_404(model_id)
    scenario = ThreatScenario.query.get_or_404(scenario_id)
    if scenario.threat_model_id != model.id:
        abort(404)
    form = ThreatScenarioForm(obj=scenario)
    _configure_scenario_form(form, model)
    if request.method == "GET":
        # Pre-fill CIA checkboxes and enum fields
        form.stride_category.data = scenario.stride_category.value if scenario.stride_category else None
        form.treatment.data = scenario.treatment.value if scenario.treatment else ""
        form.status.data = scenario.status.value if scenario.status else None
        form.asset_id.data = str(scenario.asset_id) if scenario.asset_id else ""
        form.owner_id.data = str(scenario.owner_id) if scenario.owner_id else ""
        form.csa_control_ids.data = [str(c.id) for c in scenario.controls]
        form.residual_likelihood.data = str(scenario.residual_likelihood) if scenario.residual_likelihood else ""
        form.residual_impact.data = str(scenario.residual_impact) if scenario.residual_impact else ""
        form.library_entry_id.data = str(scenario.library_entry_id) if scenario.library_entry_id else ""
        form.methodology.data = scenario.methodology or "STRIDE"
        form.pasta_stage.data = scenario.pasta_stage or ""
        cia = scenario.affected_cia or ""
        form.cia_c.data = "C" in cia
        form.cia_i.data = "I" in cia
        form.cia_a.data = "A" in cia
        # Pre-fill plural fields
        form.asset_ids.data = [str(a.id) for a in scenario.assigned_assets] or (
            [str(scenario.asset_id)] if scenario.asset_id else []
        )
        form.stride_category_ids.data = [link.stride_category for link in scenario.stride_category_links] or (
            [scenario.stride_category.value] if scenario.stride_category else []
        )
    submitted = form.validate_on_submit()
    # A scenario needs at least one threatened asset (decision 20261119-0800).
    # Legacy scenarios (only the scalar asset_id) keep their silent backfill.
    is_legacy = not scenario.assigned_assets and scenario.asset_id
    if form.is_submitted() and not any(form.asset_ids.data or []) and not is_legacy:
        form.asset_ids.errors.append(_("threat.scenario_form.assets_required"))
        submitted = False
    if submitted:
        cia = _build_cia(form)
        stride_cat_value = form.stride_category.data or "spoofing"
        prev_assets = list(scenario.assigned_assets)
        prev_categories = list(scenario.stride_category_links)
        scenario.stride_category = StrideCategory(stride_cat_value)
        scenario.asset_id = int(form.asset_id.data) if form.asset_id.data else None
        scenario.title = (form.title.data or "").strip()
        scenario.description = form.description.data
        scenario.threat_actor = (form.threat_actor.data or "").strip() or None
        scenario.attack_vector = form.attack_vector.data
        scenario.preconditions = form.preconditions.data
        scenario.impact_description = form.impact_description.data
        scenario.affected_cia = cia or None
        scenario.impact_areas = sorted(form.impact_areas.data or [])
        scenario.likelihood = int(form.likelihood.data)
        scenario.impact_score = int(form.impact_score.data)
        scenario.treatment = TreatmentOption(form.treatment.data) if form.treatment.data else None
        # Computed residual selects are disabled and not posted; keep the stored
        # values then, so they are the starting point once the form is manual again.
        if "residual_likelihood" in request.form:
            scenario.residual_likelihood = int(form.residual_likelihood.data) if form.residual_likelihood.data else None
        if "residual_impact" in request.form:
            scenario.residual_impact = int(form.residual_impact.data) if form.residual_impact.data else None
        scenario.status = ScenarioStatus(form.status.data)
        scenario.owner_id = int(form.owner_id.data) if form.owner_id.data else None
        scenario.library_entry_id = int(form.library_entry_id.data) if form.library_entry_id.data else None
        scenario.methodology = form.methodology.data or "STRIDE"
        scenario.pasta_stage = form.pasta_stage.data or None
        apply_risk_score(scenario)
        apply_residual_risk_score(scenario)
        _attach_controls(scenario, form)
        apply_control_residual(scenario)

        # Plural asset assignments (US1) — only update when field was submitted
        selected_asset_ids = [int(v) for v in (form.asset_ids.data or []) if v]
        if selected_asset_ids:
            set_scenario_assets(scenario, selected_asset_ids, model.assets)
        elif not scenario.assigned_assets and scenario.asset_id:
            # Legacy no-op save: backfill plural from scalar without forcing change
            set_scenario_assets(scenario, [scenario.asset_id], model.assets)

        # Plural STRIDE-LM category assignments (US2 – STRIDE only)
        methodology = scenario.methodology or "STRIDE"
        selected_categories = form.stride_category_ids.data or []
        if methodology == "STRIDE" and selected_categories:
            set_scenario_stride_categories(scenario, selected_categories)
        elif methodology == "STRIDE" and not scenario.stride_category_links and stride_cat_value:
            set_scenario_stride_categories(scenario, [stride_cat_value])

        _log_asset_audit(scenario, prev_assets, list(scenario.assigned_assets))
        _log_category_audit(scenario, prev_categories, list(scenario.stride_category_links))
        sync_scenario_to_risk(scenario)
        sync_scenario_controls_to_ssp(scenario)
        log_event(
            action="threat_scenario_updated",
            entity_type="threat_scenario",
            entity_id=scenario.id,
            details={"title": scenario.title},
        )
        db.session.commit()
        flash(_("threat.flash.scenario_updated"), "success")
        return redirect(url_for("threat.scenario_detail", model_id=model.id, scenario_id=scenario.id))
    return render_template(
        "threat/scenario_form.html", form=form, model=model, scenario=scenario, effect=_form_control_effect(form)
    )


@bp.route("/<int:model_id>/scenarios/<int:scenario_id>/sync-risk", methods=["POST"])
@login_required
def scenario_sync_risk(model_id: int, scenario_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    scenario = ThreatScenario.query.get_or_404(scenario_id)
    if scenario.threat_model_id != model.id:
        abort(404)
    try:
        sync_scenario_to_risk(scenario)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        flash(_("threat.flash.risk_sync_error").format(error=str(exc)), "danger")
        return redirect(url_for("threat.scenario_detail", model_id=model.id, scenario_id=scenario.id))
    if scenario.risk_id:
        flash(_("threat.flash.risk_synced"), "success")
    else:
        flash(_("threat.flash.risk_sync_skipped"), "info")
    return redirect(url_for("threat.scenario_detail", model_id=model.id, scenario_id=scenario.id))


@bp.route("/<int:model_id>/scenarios/<int:scenario_id>/delete", methods=["POST"])
@login_required
def scenario_delete(model_id: int, scenario_id: int):
    _require_edit_access()
    model = _get_model_or_404(model_id)
    scenario = ThreatScenario.query.get_or_404(scenario_id)
    if scenario.threat_model_id != model.id:
        abort(404)
    db.session.delete(scenario)
    log_event(
        action="threat_scenario_deleted",
        entity_type="threat_scenario",
        entity_id=scenario_id,
        details={"title": scenario.title, "model_id": model.id},
    )
    db.session.commit()
    flash(_("threat.flash.scenario_deleted"), "info")
    return redirect(url_for("threat.model_detail", model_id=model.id))


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------


@bp.route("/<int:model_id>/export/csv")
@login_required
def export_csv(model_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    if model.is_pasta:
        csv_data = export_pasta_findings_csv_with_scores(model)
    else:
        csv_data = export_scenarios_csv(model.scenarios)
    response = make_response(csv_data)
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    slug = model.title.lower().replace(" ", "_")[:40]
    response.headers["Content-Disposition"] = (
        f'attachment; filename="threat_model_{model.id}_{slug}.csv"'
    )
    log_event(
        action="threat_model.exported",
        entity_type="threat_model",
        entity_id=model.id,
        details={"format": "csv", "title": model.title, "methodology": model.methodology},
    )
    db.session.commit()
    return response


@bp.route("/<int:model_id>/export/html")
@login_required
def export_html(model_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    theme = "dark" if not (current_user.is_authenticated and current_user.theme_preference == "light") else "light"
    template = "threat/pasta_export_report.html" if model.is_pasta else "threat/export_report.html"
    html = render_template(
        template,
        model=model,
        export_mode=True,
        theme=theme,
        StrideCategory=StrideCategory,
        RiskLevel=RiskLevel,
        ScenarioStatus=ScenarioStatus,
        PastaStageStatus=PastaStageStatus,
    )
    response = make_response(html)
    response.headers["Content-Type"] = "text/html; charset=utf-8"
    slug = model.title.lower().replace(" ", "_")[:40]
    response.headers["Content-Disposition"] = (
        f'attachment; filename="threat_model_{model.id}_{slug}.html"'
    )
    log_event(
        action="threat_model.exported",
        entity_type="threat_model",
        entity_id=model.id,
        details={"format": "html", "title": model.title},
    )
    db.session.commit()
    return response


@bp.route("/<int:model_id>/export/pdf")
@login_required
def export_pdf(model_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    theme = "dark" if not (current_user.is_authenticated and current_user.theme_preference == "light") else "light"
    template = "threat/pasta_export_report.html" if model.is_pasta else "threat/export_report.html"
    html = render_export_template(
        template,
        as_pdf=True,
        model=model,
        export_mode=True,
        theme=theme,
        StrideCategory=StrideCategory,
        RiskLevel=RiskLevel,
        ScenarioStatus=ScenarioStatus,
        PastaStageStatus=PastaStageStatus,
    )
    pdf_bytes = html_to_pdf_bytes(html)
    response = make_response(pdf_bytes)
    response.headers["Content-Type"] = "application/pdf"
    slug = model.title.lower().replace(" ", "_")[:40]
    response.headers["Content-Disposition"] = (
        f'attachment; filename="threat_model_{model.id}_{slug}.pdf"'
    )
    log_event(
        action="threat_model.exported",
        entity_type="threat_model",
        entity_id=model.id,
        details={"format": "pdf", "title": model.title},
    )
    db.session.commit()
    return response


@bp.post("/<int:model_id>/export/pdf/request")
@login_required
def request_pdf_export(model_id: int):
    """Enqueue asynchronous PDF export; returns job ID or falls back to sync."""
    _require_access()
    from ...extensions import task_queue

    model = _get_model_or_404(model_id)
    theme = "dark" if not (current_user.is_authenticated and current_user.theme_preference == "light") else "light"
    html = render_export_template(
        "threat/export_report.html",
        as_pdf=True,
        model=model,
        export_mode=True,
        theme=theme,
        StrideCategory=StrideCategory,
        RiskLevel=RiskLevel,
        ScenarioStatus=ScenarioStatus,
    )

    if task_queue:
        job = task_queue.enqueue(
            "scaffold.apps.threat.tasks.generate_pdf_task",
            model_id,
            html,
            job_timeout=120,
        )
        log_event(
            action="threat_model.export_requested",
            entity_type="threat_model",
            entity_id=model.id,
            details={"format": "pdf", "title": model.title, "job_id": job.id},
        )
        db.session.commit()
        return jsonify({"job_id": job.id}), 202

    # Synchronous fallback when Redis/RQ is not configured
    pdf_bytes = html_to_pdf_bytes(html)
    response = make_response(pdf_bytes)
    response.headers["Content-Type"] = "application/pdf"
    slug = model.title.lower().replace(" ", "_")[:40]
    response.headers["Content-Disposition"] = (
        f'attachment; filename="threat_model_{model.id}_{slug}.pdf"'
    )
    log_event(
        action="threat_model.exported",
        entity_type="threat_model",
        entity_id=model.id,
        details={"format": "pdf", "title": model.title},
    )
    db.session.commit()
    return response


@bp.get("/export/status/<job_id>")
@login_required
def export_status(job_id: str):
    """Poll the status of an async PDF export job."""
    from ...extensions import get_redis

    try:
        from rq.job import Job

        job = Job.fetch(job_id, connection=get_redis())
    except Exception:
        return jsonify({"status": "not_found"}), 404

    if job.is_finished:
        return jsonify({"status": "done", "path": job.result})
    if job.is_failed:
        return jsonify({"status": "failed"}), 500
    return jsonify({"status": "pending"})


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_cia(form: ThreatScenarioForm) -> str:
    cia = ""
    if form.cia_c.data:
        cia += "C"
    if form.cia_i.data:
        cia += "I"
    if form.cia_a.data:
        cia += "A"
    return cia


def _attach_controls(scenario: ThreatScenario, form: ThreatScenarioForm) -> None:
    selected_ids = [int(v) for v in (form.csa_control_ids.data or []) if v]
    if selected_ids:
        controls = Control.query.filter(Control.id.in_(selected_ids)).all()
    else:
        controls = []
    scenario.controls = controls


def _log_asset_audit(
    scenario: ThreatScenario,
    before: list,
    after: list,
) -> None:
    """Emit add/remove audit events for asset assignment changes."""
    before_ids = {a.id for a in before}
    after_ids = {a.id for a in after}
    added = after_ids - before_ids
    removed = before_ids - after_ids
    if added or removed:
        log_event(
            action="threat_scenario_assets_changed",
            entity_type="threat_scenario",
            entity_id=scenario.id,
            details={
                "added_asset_ids": sorted(added),
                "removed_asset_ids": sorted(removed),
            },
        )


def _log_category_audit(
    scenario: ThreatScenario,
    before: list,
    after: list,
) -> None:
    """Emit add/remove audit events for STRIDE-LM category assignment changes."""
    before_vals = {link.stride_category for link in before}
    after_vals = {link.stride_category for link in after}
    added = after_vals - before_vals
    removed = before_vals - after_vals
    if added or removed:
        log_event(
            action="threat_scenario_categories_changed",
            entity_type="threat_scenario",
            entity_id=scenario.id,
            details={
                "added_categories": sorted(added),
                "removed_categories": sorted(removed),
            },
        )


# ---------------------------------------------------------------------------
# New-from-library scenario shortcut
# ---------------------------------------------------------------------------


@bp.route("/<int:model_id>/scenarios/new-from-library/<int:entry_id>", methods=["GET"])
@login_required
def scenario_new_from_library(model_id: int, entry_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    entry = ThreatLibraryEntry.query.get_or_404(entry_id)
    form = ThreatScenarioForm()
    _configure_scenario_form(form, model)
    # Pre-fill from library entry
    form.title.data = entry.name
    form.description.data = entry.description or ""
    form.mitigation.data = entry.suggested_mitigation or ""
    form.library_entry_id.data = str(entry.id)
    if entry.stride_hint:
        form.stride_category.data = entry.stride_hint
    if entry.framework and entry.framework.name == "PASTA":
        form.methodology.data = "PASTA"
        form.pasta_stage.data = entry.category or ""
    elif entry.framework and "LINDDUN" in entry.framework.name:
        form.methodology.data = "LINDDUN"
    elif entry.framework and "OWASP" in entry.framework.name:
        form.methodology.data = "OWASP"
    return render_template(
        "threat/scenario_form.html", form=form, model=model, scenario=None, effect=_form_control_effect(form)
    )


# ---------------------------------------------------------------------------
# Threat Library
# ---------------------------------------------------------------------------


@bp.route("/library/")
@login_required
def library_index():
    _require_access()
    frameworks = ThreatFramework.query.order_by(ThreatFramework.name).all()
    return render_template("threat/library/index.html", frameworks=frameworks)


@bp.route("/library/<int:fw_id>/")
@login_required
def library_entries(fw_id: int):
    _require_access()
    framework = ThreatFramework.query.get_or_404(fw_id)
    q = request.args.get("q", "").strip()
    cat = request.args.get("category", "").strip()
    query = ThreatLibraryEntry.query.filter_by(framework_id=fw_id)
    if q:
        query = query.filter(
            ThreatLibraryEntry.name.ilike(f"%{q}%") | ThreatLibraryEntry.description.ilike(f"%{q}%")
        )
    if cat:
        query = query.filter_by(category=cat)
    entries = query.order_by(ThreatLibraryEntry.category, ThreatLibraryEntry.name).all()
    categories = (
        db.session.query(ThreatLibraryEntry.category)
        .filter_by(framework_id=fw_id)
        .distinct()
        .order_by(ThreatLibraryEntry.category)
        .all()
    )
    categories = [c[0] for c in categories if c[0]]
    return render_template(
        "threat/library/entries.html",
        framework=framework,
        entries=entries,
        categories=categories,
        q=q,
        selected_cat=cat,
    )


@bp.route("/library/<int:fw_id>/new", methods=["GET", "POST"])
@login_required
def library_entry_new(fw_id: int):
    _require_access()
    framework = ThreatFramework.query.get_or_404(fw_id)
    form = ThreatLibraryEntryForm()
    if form.validate_on_submit():
        entry = ThreatLibraryEntry(
            framework_id=fw_id,
            name=(form.name.data or "").strip(),
            category=(form.category.data or "").strip() or None,
            description=form.description.data,
            suggested_mitigation=form.suggested_mitigation.data,
            is_custom=True,
            created_by_id=current_user.id,
        )
        db.session.add(entry)
        db.session.flush()
        log_event(
            action="threat_library_entry_created",
            entity_type="threat_library_entry",
            entity_id=entry.id,
            details={"name": entry.name, "framework": framework.name},
        )
        db.session.commit()
        flash(_("threat.library.flash.entry_created"), "success")
        return redirect(url_for("threat.library_entries", fw_id=fw_id))
    return render_template("threat/library/entry_form.html", form=form, framework=framework, entry=None)


@bp.route("/library/entries/<int:eid>/edit", methods=["GET", "POST"])
@login_required
def library_entry_edit(eid: int):
    _require_access()
    entry = ThreatLibraryEntry.query.get_or_404(eid)
    if not entry.is_custom:
        abort(403)
    if entry.created_by_id != current_user.id and not current_user.has_role(ROLE_ADMIN):
        abort(403)
    form = ThreatLibraryEntryForm(obj=entry)
    if form.validate_on_submit():
        entry.name = (form.name.data or "").strip()
        entry.category = (form.category.data or "").strip() or None
        entry.description = form.description.data
        entry.suggested_mitigation = form.suggested_mitigation.data
        log_event(
            action="threat_library_entry_updated",
            entity_type="threat_library_entry",
            entity_id=entry.id,
            details={"name": entry.name},
        )
        db.session.commit()
        flash(_("threat.library.flash.entry_updated"), "success")
        return redirect(url_for("threat.library_entries", fw_id=entry.framework_id))
    return render_template("threat/library/entry_form.html", form=form, framework=entry.framework, entry=entry)


@bp.route("/library/entries/<int:eid>/delete", methods=["POST"])
@login_required
def library_entry_delete(eid: int):
    _require_access()
    entry = ThreatLibraryEntry.query.get_or_404(eid)
    if not entry.is_custom:
        abort(403)
    if entry.created_by_id != current_user.id and not current_user.has_role(ROLE_ADMIN):
        abort(403)
    fw_id = entry.framework_id
    db.session.delete(entry)
    log_event(
        action="threat_library_entry_deleted",
        entity_type="threat_library_entry",
        entity_id=eid,
        details={"name": entry.name},
    )
    db.session.commit()
    flash(_("threat.library.flash.entry_deleted"), "info")
    return redirect(url_for("threat.library_entries", fw_id=fw_id))


@bp.route("/library/entries/<int:eid>/json")
@login_required
def library_entry_json(eid: int):
    _require_access()
    entry = ThreatLibraryEntry.query.get_or_404(eid)
    return jsonify({
        "id": entry.id,
        "name": entry.name,
        "description": entry.description or "",
        "category": entry.category or "",
        "suggested_mitigation": entry.suggested_mitigation or "",
        "stride_hint": entry.stride_hint or "",
        "framework_name": entry.framework.name if entry.framework else "",
    })


# ---------------------------------------------------------------------------
# Threat Products
# ---------------------------------------------------------------------------


@bp.route("/products/")
@login_required
def product_list():
    _require_access()
    products = (
        ThreatProduct.query
        .options(sa.orm.selectinload(ThreatProduct.models))
        .order_by(ThreatProduct.name)
        .all()
    )
    return render_template("threat/products/index.html", products=products)


@bp.route("/products/new", methods=["GET", "POST"])
@login_required
def product_new():
    _require_access()
    form = ThreatProductForm()
    form.owner_id.choices = user_choices()
    if form.validate_on_submit():
        product = ThreatProduct(
            name=(form.name.data or "").strip(),
            description=form.description.data,
            owner_id=int(form.owner_id.data) if form.owner_id.data else None,
        )
        db.session.add(product)
        db.session.flush()
        log_event(
            action="threat_product_created",
            entity_type="threat_product",
            entity_id=product.id,
            details={"name": product.name},
        )
        db.session.commit()
        flash(_("threat.product.flash.created"), "success")
        return redirect(url_for("threat.product_detail", product_id=product.id))
    return render_template("threat/products/form.html", form=form, product=None)


@bp.route("/products/<int:product_id>/")
@login_required
def product_detail(product_id: int):
    _require_access()
    product = ThreatProduct.query.get_or_404(product_id)
    models = (
        ThreatModel.query
        .filter_by(product_id=product_id, is_archived=False)
        .options(sa.orm.selectinload(ThreatModel.scenarios))
        .order_by(ThreatModel.created_at.desc())
        .all()
    )
    unlinked_models = (
        ThreatModel.query
        .filter_by(product_id=None, is_archived=False)
        .order_by(ThreatModel.title)
        .all()
    )
    return render_template(
        "threat/products/detail.html",
        product=product,
        models=models,
        unlinked_models=unlinked_models,
        RiskLevel=RiskLevel,
    )


@bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def product_edit(product_id: int):
    _require_access()
    product = ThreatProduct.query.get_or_404(product_id)
    form = ThreatProductForm(obj=product)
    form.owner_id.choices = user_choices()
    if request.method == "GET":
        form.owner_id.data = str(product.owner_id) if product.owner_id else ""
    if form.validate_on_submit():
        product.name = (form.name.data or "").strip()
        product.description = form.description.data
        product.owner_id = int(form.owner_id.data) if form.owner_id.data else None
        log_event(
            action="threat_product_updated",
            entity_type="threat_product",
            entity_id=product.id,
            details={"name": product.name},
        )
        db.session.commit()
        flash(_("threat.product.flash.updated"), "success")
        return redirect(url_for("threat.product_detail", product_id=product.id))
    return render_template("threat/products/form.html", form=form, product=product)


@bp.route("/products/<int:product_id>/archive", methods=["POST"])
@login_required
def product_archive(product_id: int):
    _require_access()
    product = ThreatProduct.query.get_or_404(product_id)
    product.is_archived = not product.is_archived
    log_event(
        action="threat_product_archived" if product.is_archived else "threat_product_unarchived",
        entity_type="threat_product",
        entity_id=product.id,
        details={"name": product.name},
    )
    db.session.commit()
    flash(_("threat.product.flash.archived") if product.is_archived else _("threat.product.flash.unarchived"), "info")
    return redirect(url_for("threat.product_list"))


@bp.route("/products/<int:product_id>/add-model/<int:model_id>", methods=["POST"])
@login_required
def product_add_model(product_id: int, model_id: int):
    _require_access()
    ThreatProduct.query.get_or_404(product_id)
    model = ThreatModel.query.get_or_404(model_id)
    model.product_id = product_id
    db.session.commit()
    flash(_("threat.product.flash.model_added"), "success")
    return redirect(url_for("threat.product_detail", product_id=product_id))


# ---------------------------------------------------------------------------
# Mitigation Actions
# ---------------------------------------------------------------------------


@bp.route("/<int:model_id>/scenarios/<int:scenario_id>/mitigations/new", methods=["GET", "POST"])
@login_required
def mitigation_new(model_id: int, scenario_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    scenario = ThreatScenario.query.get_or_404(scenario_id)
    if scenario.threat_model_id != model.id:
        abort(404)
    form = ThreatMitigationActionForm()
    form.assigned_to_id.choices = user_choices()
    if form.validate_on_submit():
        action = ThreatMitigationAction(
            scenario_id=scenario.id,
            title=(form.title.data or "").strip(),
            description=form.description.data,
            status=MitigationStatus(form.status.data),
            assigned_to_id=int(form.assigned_to_id.data) if form.assigned_to_id.data else None,
            due_date=form.due_date.data,
            notes=form.notes.data,
        )
        db.session.add(action)
        db.session.flush()
        sync_mitigation_to_poam(action)
        log_event(
            action="threat_mitigation_created",
            entity_type="threat_mitigation_action",
            entity_id=action.id,
            details={"title": action.title, "scenario_id": scenario.id},
        )
        db.session.commit()
        flash(_("threat.mitigation.flash.created"), "success")
        return redirect(url_for("threat.scenario_detail", model_id=model.id, scenario_id=scenario.id))
    return render_template(
        "threat/mitigation_form.html",
        form=form,
        model=model,
        scenario=scenario,
        action=None,
    )


@bp.route("/<int:model_id>/scenarios/<int:scenario_id>/mitigations/<int:action_id>/edit", methods=["GET", "POST"])
@login_required
def mitigation_edit(model_id: int, scenario_id: int, action_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    scenario = ThreatScenario.query.get_or_404(scenario_id)
    if scenario.threat_model_id != model.id:
        abort(404)
    action = ThreatMitigationAction.query.get_or_404(action_id)
    if action.scenario_id != scenario.id:
        abort(404)
    form = ThreatMitigationActionForm(obj=action)
    form.assigned_to_id.choices = user_choices()
    if request.method == "GET":
        form.status.data = action.status.value
        form.assigned_to_id.data = str(action.assigned_to_id) if action.assigned_to_id else ""
    if form.validate_on_submit():
        action.title = (form.title.data or "").strip()
        action.description = form.description.data
        action.status = MitigationStatus(form.status.data)
        action.assigned_to_id = int(form.assigned_to_id.data) if form.assigned_to_id.data else None
        action.due_date = form.due_date.data
        action.notes = form.notes.data
        sync_mitigation_to_poam(action)
        log_event(
            action="threat_mitigation_updated",
            entity_type="threat_mitigation_action",
            entity_id=action.id,
            details={"title": action.title},
        )
        db.session.commit()
        flash(_("threat.mitigation.flash.updated"), "success")
        return redirect(url_for("threat.scenario_detail", model_id=model.id, scenario_id=scenario.id))
    return render_template(
        "threat/mitigation_form.html",
        form=form,
        model=model,
        scenario=scenario,
        action=action,
    )


@bp.route("/<int:model_id>/scenarios/<int:scenario_id>/mitigations/<int:action_id>/delete", methods=["POST"])
@login_required
def mitigation_delete(model_id: int, scenario_id: int, action_id: int):
    _require_access()
    model = _get_model_or_404(model_id)
    scenario = ThreatScenario.query.get_or_404(scenario_id)
    if scenario.threat_model_id != model.id:
        abort(404)
    action = ThreatMitigationAction.query.get_or_404(action_id)
    if action.scenario_id != scenario.id:
        abort(404)
    db.session.delete(action)
    log_event(
        action="threat_mitigation_deleted",
        entity_type="threat_mitigation_action",
        entity_id=action_id,
        details={"title": action.title, "scenario_id": scenario.id},
    )
    db.session.commit()
    flash(_("threat.mitigation.flash.deleted"), "info")
    return redirect(url_for("threat.scenario_detail", model_id=model.id, scenario_id=scenario.id))
