"""Routes for the security and assessment tools module."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, NamedTuple

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user

from ...core.audit import log_event
from ...core.pdf_export import (
    html_to_pdf_bytes,
    load_export_css,
    render_export_template,
)
from ...extensions import db, limiter
from . import ai_act
from . import cloud_sovereignty as sovereignty
from .answers import InvalidAnswersError
from .services import lookup_vulnerability

bp = Blueprint(
    "tools",
    __name__,
    url_prefix="/tools",
    template_folder="templates",
)


class ResultsTool(NamedTuple):
    """A tool whose results the server works out from the posted answers."""

    module: Any  # has parse_answers() and evaluate()
    results_template: str
    export_template: str
    file_name: str


RESULTS_TOOLS = {
    "cloud-sovereignty": ResultsTool(
        sovereignty,
        "tools/_cloud_sovereignty_results.html",
        "tools/cloud_sovereignty_export.html",
        "Cloud-Sovereignty-Assessment",
    ),
    "ai-act": ResultsTool(
        ai_act,
        "tools/_ai_act_results.html",
        "tools/ai_act_export.html",
        "AI-Act-Assessment",
    ),
}

TOOLS_MENU = [
    {
        "endpoint": "tools.cvss_calculator",
        "label": "CVSS Risk Calculator",
        "description": "Calculate adjusted risk from CVSSv3, business impact, exposure, and exploit availability.",
        "icon": "🔢",
    },
    {
        "endpoint": "tools.risk_tool",
        "label": "Risk Description Generator",
        "description": "Build a structured risk description sentence in Dutch.",
        "icon": "📝",
    },
    {
        "endpoint": "tools.ai_act_checker",
        "label": "EU AI Act Compliance Checker",
        "description": "Step-by-step compliance screening against the EU AI Act.",
        "icon": "🤖",
    },
    {
        "endpoint": "tools.cloud_sovereignty",
        "label": "Cloud Sovereignty Framework",
        "description": "Assess your cloud provider against the EU sovereignty requirements.",
        "icon": "☁️",
    },
    {
        "endpoint": "tools.security_roadmap",
        "label": "Cybersecurity Roadmap",
        "description": "Map maturity levels and generate a growth plan per security domain.",
        "icon": "🗺️",
    },
]


@bp.get("/")
def index():
    return render_template("tools/index.html", tools=TOOLS_MENU)


@bp.get("/cvss-calculator")
def cvss_calculator():
    return render_template("tools/cvss_calculator.html")


@bp.get("/cvss-calculator/lookup")
def cvss_calculator_lookup():
    result = lookup_vulnerability(
        request.args.get("vulnerability_identifier"),
        nvd_api_key=current_app.config.get("NVD_API_KEY", ""),
        nvd_timeout=current_app.config.get("NVD_LOOKUP_TIMEOUT_SECONDS", 5),
        kev_timeout=current_app.config.get("KEV_LOOKUP_TIMEOUT_SECONDS", 5),
    )
    return jsonify(result)


@bp.get("/risk-tool")
def risk_tool():
    return render_template("tools/risk_tool.html")


@bp.get("/ai-act-checker")
def ai_act_checker():
    return render_template(
        "tools/ai_act_checker.html", export_needs_login=_export_needs_login()
    )


@bp.get("/cloud-sovereignty")
def cloud_sovereignty():
    questions = {
        dimension.number: [
            {"id": q.id, "text": q.text, "hint": q.hint, "critical": q.critical}
            for q in dimension.questions
        ]
        for dimension in sovereignty.DIMENSIONS
    }
    return render_template(
        "tools/cloud_sovereignty.html",
        questions=questions,
        export_needs_login=_export_needs_login(),
    )


@bp.get("/security-roadmap")
def security_roadmap():
    return render_template("tools/security_roadmap.html")


@bp.url_value_preprocessor
def _limit_posted_size(endpoint: str | None, values: dict[str, Any] | None) -> None:
    """Refuse a large body (413) before anything, the CSRF check included, reads it."""

    if endpoint in ("tools.results", "tools.export_pdf"):
        request.max_content_length = current_app.config["TOOLS_PDF_EXPORT_MAX_BYTES"]


@bp.post("/<tool>/results")
def results(tool: str):
    """Return the results for the posted answers as an HTML fragment for the page."""

    if tool not in RESULTS_TOOLS:
        abort(404)
    return render_template(
        RESULTS_TOOLS[tool].results_template,
        **_posted_results(RESULTS_TOOLS[tool], {"answers"}),
    )


@bp.post("/export-pdf")
@limiter.limit(lambda: current_app.config["TOOLS_PDF_EXPORT_RATE_LIMIT"])
def export_pdf():
    """Return the results for the posted answers as a PDF.

    The browser sends answers, never HTML: the server makes the document itself.
    """

    if _export_needs_login():
        return redirect(url_for("auth.login"))
    name = request.form.get("tool", "")
    if name not in RESULTS_TOOLS:
        abort(400)
    tool = RESULTS_TOOLS[name]
    context = _posted_results(tool, {"answers", "tool"})
    html = render_export_template(
        tool.export_template, as_pdf=True, export_css=load_export_css(), **context
    )
    try:
        pdf_bytes = html_to_pdf_bytes(html)
    except RuntimeError as exc:
        current_app.logger.error("PDF export failed: %s", exc)
        abort(500)

    log_event(
        action="tools.exported",
        entity_type="tool",
        entity_id=name,
        details={"format": "pdf"},
    )
    db.session.commit()
    response = current_app.response_class(pdf_bytes, mimetype="application/pdf")
    filename = _file_name(tool, context)
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _export_needs_login() -> bool:
    required = current_app.config["TOOLS_PDF_EXPORT_REQUIRE_LOGIN"]
    return required and not current_user.is_authenticated


def _posted_results(tool: ResultsTool, fields: set[str]) -> dict[str, Any]:
    """Check the form and work out the results; anything unexpected is a 400."""

    if set(request.form) - {"csrf_token"} != fields:
        abort(400)
    try:
        answers = tool.module.parse_answers(json.loads(request.form["answers"]))
    except (InvalidAnswersError, ValueError, RecursionError):
        abort(400)
    return {"results": tool.module.evaluate(answers), "completed_on": datetime.now()}


def _file_name(tool: ResultsTool, context: dict[str, Any]) -> str:
    app_name = getattr(context["results"], "app_name", "")
    subject = "".join(ch if ch.isascii() and ch.isalnum() else "-" for ch in app_name)
    parts = (tool.file_name, subject, f"{context['completed_on']:%Y-%m-%d}")
    return "-".join(part for part in parts if part) + ".pdf"
