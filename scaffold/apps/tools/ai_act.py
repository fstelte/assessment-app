"""EU AI Act checker: which class a system falls in and what follows from that.

The results on the page and the PDF both come from this module, so they cannot differ.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NamedTuple

from .answers import InvalidAnswersError


class Classification(NamedTuple):
    level: str
    kind: str  # what the obligations depend on; two levels can share one
    style: str
    icon: str
    title: str
    name: str
    description: str


class Obligation(NamedTuple):
    level: str  # high, medium or info
    icon: str
    text: str


class Reference(NamedTuple):
    article: str
    url: str
    description: str


class Row(NamedTuple):
    question: str
    answer: str


class Label(NamedTuple):
    icon: str
    name: str
    summary: str  # in the table with all answers


NONE = "none"
UNKNOWN = "—"
MAX_NAME_LENGTH = 120

ROLES = {
    "provider": Label("🏭", "Provider", "Provider"),
    "deployer": Label("🏢", "Deployer", "Deployer"),
    "importer": Label("🚢", "Importer", "Importer"),
    "distributor": Label("📦", "Distributor", "Distributor"),
    "product_manufacturer": Label("🔧", "Product Manufacturer", "Product Manufacturer"),
}
SYSTEM_TYPES = {
    "ml": Label("🧠", "Machine Learning", "Machine Learning"),
    "gpai": Label("🤖", "General-Purpose AI (GPAI)", "General-Purpose AI"),
    "rule_based": Label("📐", "Rules-Based / Expert System", "Rules-Based"),
    "hybrid": Label("🔀", "Hybrid System", "Hybrid"),
    "not_ai": Label("💻", "Traditional Software (Not AI)", "Not an AI System"),
}
SCOPES = {
    "eu_market": Label("🇪🇺", "EU Market Deployment", "EU Market"),
    "output_in_eu": Label("🌐", "Outputs Used in EU", "Output used in EU"),
    "research": Label("🔬", "Research & Development", "Research only"),
    "military": Label("🛡️", "Military / Defence", "Military/Defence"),
    "private": Label("🏠", "Private Use", "Private use"),
}
GPAI_SYSTEMIC = {
    "yes": "Yes — systemic risk",
    "no": "No — standard GPAI",
    "unknown": "Unknown",
}
PROHIBITED = {
    "subliminal": "Subliminal manipulation",
    "vulnerability": "Exploiting vulnerabilities",
    "social_scoring": "Social scoring",
    "predictive_policing": "Predictive policing",
    "face_scraping": "Facial image scraping",
    "emotion_work_edu": "Emotion recognition (work/edu)",
    "biometric_cat_sensitive": "Biometric categorisation (sensitive)",
    "realtime_biometric": "Real-time biometric ID (law enforcement)",
    NONE: "None",
}
ANNEX_1 = {
    "machinery": "Machinery",
    "medical": "Medical Devices",
    "aviation": "Aviation",
    "automotive": "Automotive",
    "railway": "Railway",
    NONE: "Not applicable",
}
ANNEX_3 = {
    "biometrics": "Biometrics",
    "critical_infra": "Critical Infrastructure",
    "education": "Education",
    "employment": "Employment",
    "essential_services": "Essential Services",
    "law_enforcement": "Law Enforcement",
    "migration": "Migration/Asylum",
    "justice": "Justice/Democracy",
    NONE: "None",
}
TRANSPARENCY = {
    "chatbot": "Human-AI interaction",
    "synthetic_content": "Synthetic content generation",
    "emotion_biometric": "Emotion/biometric recognition",
    "deepfake": "Deepfakes",
    "public_info_text": "Public information text",
    NONE: "None",
}

# What the questionnaire can send: one choice, or several of which "none" excludes the rest.
SINGLE_CHOICE = {
    "role": ROLES,
    "system_type": SYSTEM_TYPES,
    "gpai_systemic": GPAI_SYSTEMIC,
    "annex1": ANNEX_1,
    "scope": SCOPES,
}
MULTIPLE_CHOICE = {
    "prohibited": PROHIBITED,
    "annex3": ANNEX_3,
    "transparency": TRANSPARENCY,
}

CLASSIFICATIONS = {
    "prohibited": Classification(
        level="prohibited",
        kind="prohibited",
        style="prohibited",
        icon="🚫",
        title="Prohibited AI System",
        name="Prohibited AI System",
        description=(
            "Your AI system falls under at least one prohibited practice under "
            "Article 5 AI Act. Such systems may not be placed on the market, put "
            "into service, or used in the EU. Violations can result in fines up to "
            "€35 million or 7% of global annual turnover."
        ),
    ),
    "high-risk": Classification(
        level="high-risk",
        kind="high-risk",
        style="high-risk",
        icon="⚠️",
        title="High-Risk AI System",
        name="High-Risk AI System",
        description=(
            "Your AI system is classified as high-risk under Article 6 (Annex I or "
            "Annex III). It must meet extensive requirements before being placed on"
            " the market or put into service: risk management, data governance, "
            "technical documentation, transparency, human oversight, accuracy and "
            "cybersecurity."
        ),
    ),
    "high-risk-gpai": Classification(
        level="high-risk-gpai",
        kind="high-risk",
        style="high-risk",
        icon="⚠️",
        title="High-Risk GPAI System",
        name="High-Risk GPAI System",
        description=(
            "Your general-purpose AI model is used in a high-risk context. It must "
            "comply with both GPAI obligations (Chapter 5) and, where integrated "
            "into a high-risk application, the high-risk requirements of Chapter 3."
        ),
    ),
    "gpai-systemic": Classification(
        level="gpai-systemic",
        kind="gpai",
        style="gpai",
        icon="🤖",
        title="GPAI Model — Systemic Risk",
        name="GPAI Model — Systemic Risk",
        description=(
            "Your model is a general-purpose AI model with systemic risk (Art. "
            "51/55 AI Act). In addition to standard GPAI obligations, you must "
            "conduct model evaluations, adversarial testing, report serious "
            "incidents, and implement cybersecurity measures."
        ),
    ),
    "gpai": Classification(
        level="gpai",
        kind="gpai",
        style="gpai",
        icon="🤖",
        title="General-Purpose AI Model",
        name="General-Purpose AI Model",
        description=(
            "Your model is a standard GPAI model (Chapter 5 AI Act). You must "
            "maintain technical documentation, follow the EU copyright policy, "
            "publish training data summaries, and cooperate with the AI Office."
        ),
    ),
    "limited-risk": Classification(
        level="limited-risk",
        kind="limited-risk",
        style="limited-risk",
        icon="🟣",
        title="Limited Risk — Transparency Obligations",
        name="Limited Risk (Transparency Obligations)",
        description=(
            "Your AI system has limited risk but triggers specific transparency "
            "obligations under Article 50 AI Act. Users must be informed they are "
            "interacting with AI, and synthetic content must be labelled as "
            "AI-generated."
        ),
    ),
    "minimal-risk": Classification(
        level="minimal-risk",
        kind="minimal-risk",
        style="minimal-risk",
        icon="✅",
        title="Minimal / No Risk",
        name="Minimal / No Risk",
        description=(
            "Your AI system does not appear to fall within the high-risk, "
            "prohibited, or transparency-trigger categories. The AI Act imposes no "
            "mandatory requirements, though voluntary codes of conduct (Art. 95) "
            "are encouraged. Standard product liability and data protection law "
            "still applies."
        ),
    ),
    "not-applicable": Classification(
        level="not-applicable",
        kind="not-applicable",
        style="minimal-risk",
        icon="🛡️",
        title="AI Act Does Not Apply",
        name="AI Act Not Applicable",
        description=(
            "The AI Act does not apply to this system based on your answers "
            "(military/defence/national security use, or purely private individual "
            "use). Other applicable laws (national security law, GDPR, etc.) still "
            "apply."
        ),
    ),
    "research": Classification(
        level="research",
        kind="research",
        style="minimal-risk",
        icon="🔬",
        title="Research & Development — Limited Obligations",
        name="Research & Development (Limited Obligations)",
        description=(
            "AI systems used solely for scientific research and development are "
            "largely exempted from the AI Act requirements according to Article "
            "2(6). However, you must still comply when output is used outside the "
            "R&D context."
        ),
    ),
    "not-ai": Classification(
        level="not-ai",
        kind="not-ai",
        style="minimal-risk",
        icon="💻",
        title="Not an AI System (AI Act Not Applicable)",
        name="Not an AI System",
        description=(
            "Your system appears to be traditional deterministic software and does "
            "not meet the definition of an AI system under Article 3(1) AI Act. The"
            " AI Act does not apply. Standard software product liability, GDPR, and"
            " other relevant laws still apply."
        ),
    ),
}

_PROHIBITED = (
    Obligation(
        "high",
        "🚫",
        (
            "STOP: This system must NOT be placed on the market, put into service, "
            "or used (Art. 5)."
        ),
    ),
    Obligation(
        "high",
        "⚖️",
        (
            "Violations may result in fines up to €35 million or 7% of global "
            "annual turnover (Art. 99)."
        ),
    ),
    Obligation(
        "medium",
        "🔍",
        (
            "Review the specific prohibited practice and redesign or discontinue "
            "the system."
        ),
    ),
    Obligation(
        "info",
        "📞",
        (
            "Consult qualified legal counsel and your national market surveillance "
            "authority."
        ),
    ),
)

_HIGH_RISK = {
    "provider": (
        Obligation(
            "high",
            "📋",
            (
                "Establish and maintain a Risk Management System throughout the AI "
                "lifecycle (Art. 9)."
            ),
        ),
        Obligation(
            "high",
            "🗄️",
            (
                "Implement comprehensive Data and Data Governance practices for "
                "training, validation and test data (Art. 10)."
            ),
        ),
        Obligation(
            "high",
            "📝",
            (
                "Prepare and maintain Technical Documentation (Annex IV) before "
                "market placement (Art. 11)."
            ),
        ),
        Obligation(
            "high",
            "📊",
            (
                "Enable automatic recording of events/logs (logging capability) "
                "throughout the system lifecycle (Art. 12)."
            ),
        ),
        Obligation(
            "high",
            "🪟",
            (
                "Ensure transparency so deployers can understand how to use the "
                "system safely (Art. 13)."
            ),
        ),
        Obligation(
            "high",
            "👤",
            (
                "Design for effective human oversight — enable human intervention "
                "and monitoring (Art. 14)."
            ),
        ),
        Obligation(
            "high",
            "🎯",
            (
                "Ensure appropriate levels of accuracy, robustness and "
                "cybersecurity (Art. 15)."
            ),
        ),
        Obligation(
            "high",
            "✅",
            (
                "Implement Quality Management System (Art. 17) and undergo "
                "conformity assessment (Art. 43)."
            ),
        ),
        Obligation(
            "high",
            "🏷️",
            "Affix CE marking and draw up EU Declaration of Conformity (Art. 47/48).",
        ),
        Obligation(
            "medium",
            "📑",
            (
                "Register the AI system in the EU database for high-risk AI systems"
                " (Art. 49)."
            ),
        ),
        Obligation(
            "medium",
            "🔔",
            "Report serious incidents to market surveillance authorities (Art. 73).",
        ),
        Obligation(
            "medium",
            "📬",
            "Provide instructions for use to deployers (Art. 13(3)).",
        ),
        Obligation(
            "info",
            "🔄",
            (
                "Maintain post-market monitoring plan and collect performance data "
                "(Art. 72)."
            ),
        ),
    ),
    "deployer": (
        Obligation(
            "high",
            "📖",
            (
                "Use the AI system only according to the provider's instructions "
                "for use (Art. 26(1))."
            ),
        ),
        Obligation(
            "high",
            "👤",
            (
                "Ensure human oversight measures are in place during operation "
                "(Art. 26(2))."
            ),
        ),
        Obligation(
            "high",
            "📊",
            (
                "Monitor operation and report serious incidents or malfunctions to "
                "the provider (Art. 26(5))."
            ),
        ),
        Obligation(
            "medium",
            "🔔",
            (
                "Inform affected persons about AI decision-making where required "
                "(Art. 26(6))."
            ),
        ),
        Obligation(
            "medium",
            "⚖️",
            (
                "Conduct Fundamental Rights Impact Assessment if public body or "
                "certain private operator (Art. 27)."
            ),
        ),
        Obligation(
            "medium",
            "📑",
            (
                "Register use in the EU database (Art. 26(6)) and maintain logs as "
                "applicable (Art. 26(5))."
            ),
        ),
        Obligation(
            "info",
            "🏛️",
            "Cooperate with national competent authorities upon request (Art. 26(7)).",
        ),
    ),
    "importer": (
        Obligation(
            "high",
            "✅",
            (
                "Verify conformity assessment procedure and CE marking before "
                "placing on EU market (Art. 23(1))."
            ),
        ),
        Obligation(
            "high",
            "📝",
            (
                "Ensure technical documentation and instructions for use are "
                "available in required EU language (Art. 23(2))."
            ),
        ),
        Obligation(
            "medium",
            "🔁",
            (
                "Ensure provider has implemented corrective actions if AI presents "
                "risk (Art. 23(3))."
            ),
        ),
        Obligation(
            "medium",
            "📋",
            (
                "Keep a copy of the conformity assessment and Declaration of "
                "Conformity for 10 years (Art. 23(4))."
            ),
        ),
        Obligation(
            "info",
            "🔔",
            "Report serious incidents to market surveillance authorities (Art. 73).",
        ),
    ),
    "distributor": (
        Obligation(
            "high",
            "✅",
            (
                "Verify CE marking, Declaration of Conformity and instructions for "
                "use before distribution (Art. 24)."
            ),
        ),
        Obligation(
            "medium",
            "⚠️",
            (
                "Take corrective actions or withdraw AI from market if it presents "
                "a risk (Art. 24(3))."
            ),
        ),
        Obligation(
            "info",
            "🏺",
            (
                "Keep records and cooperate with market surveillance authorities "
                "(Art. 24(5))."
            ),
        ),
    ),
}

_GPAI = (
    Obligation(
        "high",
        "📋",
        (
            "Maintain up-to-date technical documentation including training "
            "methodologies and parameters (Art. 53(1a))."
        ),
    ),
    Obligation(
        "high",
        "©️",
        (
            "Implement a policy for compliance with EU copyright law, including "
            "text and data mining (Art. 53(1c))."
        ),
    ),
    Obligation(
        "high",
        "📰",
        (
            "Publish and regularly update a sufficiently detailed summary about the"
            " training data (Art. 53(1d))."
        ),
    ),
    Obligation(
        "medium",
        "🤝",
        (
            "Provide downstream providers with relevant technical documentation to "
            "enable their compliance (Art. 53(1b))."
        ),
    ),
)

_GPAI_SYSTEMIC = (
    Obligation(
        "high",
        "🔬",
        (
            "SYSTEMIC RISK: Perform model evaluations including adversarial testing"
            " before and during deployment (Art. 55(1a))."
        ),
    ),
    Obligation(
        "high",
        "🚨",
        (
            "SYSTEMIC RISK: Assess and mitigate systemic risks, including at Union "
            "level (Art. 55(1b))."
        ),
    ),
    Obligation(
        "high",
        "⚡",
        (
            "SYSTEMIC RISK: Report serious incidents and corrective actions to the "
            "AI Office without delay (Art. 55(1c))."
        ),
    ),
    Obligation(
        "high",
        "🔒",
        (
            "SYSTEMIC RISK: Ensure adequate cybersecurity protection for the model "
            "and infrastructure (Art. 55(1d))."
        ),
    ),
)

_TRANSPARENCY = {
    "chatbot": Obligation(
        "medium",
        "💬",
        (
            "Inform users they are interacting with an AI system at the time of "
            "first interaction (Art. 50(1))."
        ),
    ),
    "synthetic_content": Obligation(
        "medium",
        "🏷️",
        (
            "Mark AI-generated synthetic content (images, audio, video, text) in a "
            "machine-readable format (Art. 50(2))."
        ),
    ),
    "emotion_biometric": Obligation(
        "medium",
        "👁️",
        (
            "Inform natural persons exposed to emotion recognition or biometric "
            "categorisation systems (Art. 50(3))."
        ),
    ),
    "deepfake": Obligation(
        "medium",
        "🎭",
        (
            "Disclose that deep fake image, audio or video content has been "
            "artificially generated/manipulated (Art. 50(4))."
        ),
    ),
    "public_info_text": Obligation(
        "medium",
        "📰",
        (
            "Disclose that text published to inform the public has been "
            "AI-generated (Art. 50(4))."
        ),
    ),
}

_MINIMAL = (
    Obligation(
        "info",
        "✅",
        (
            "No mandatory AI Act obligations apply. Voluntary codes of conduct "
            "encouraged (Art. 95)."
        ),
    ),
    Obligation(
        "info",
        "📋",
        (
            "Other EU and national laws still apply (GDPR, product liability, "
            "consumer protection, etc.)."
        ),
    ),
    Obligation(
        "info",
        "🎓",
        (
            "Ensure AI literacy of staff using AI systems (Art. 4) — applies to all"
            " organisations."
        ),
    ),
)

_LITERACY = Obligation(
    "info",
    "📚",
    "Ensure appropriate AI literacy for all staff working with AI systems "
    "(Art. 4 — applies to all organisations).",
)
_NO_OBLIGATIONS = Obligation(
    "info",
    "✅",
    "No specific AI Act obligations identified for this configuration.",
)


def _article(number: int, description: str) -> Reference:
    url = f"https://ai-act-law.eu/article/{number}/"
    return Reference(f"Art. {number}", url, description)


_KIND_REFERENCES = {
    "prohibited": (_article(5, "Prohibited AI Practices"),),
    "high-risk": (
        _article(6, "High-Risk Classification"),
        _article(9, "Risk Management System"),
        _article(10, "Data Governance"),
        _article(11, "Technical Documentation"),
        _article(13, "Transparency & Logging"),
        _article(14, "Human Oversight"),
        _article(15, "Accuracy & Robustness"),
        Reference(
            "Annex III", "https://ai-act-law.eu/annex/3/", "High-Risk Use Cases"
        ),
    ),
    "gpai": (
        _article(51, "GPAI Systemic Risk Classification"),
        _article(53, "GPAI Model Obligations"),
        _article(55, "Systemic Risk Obligations"),
    ),
}
_ROLE_REFERENCES = {
    "provider": (_article(16, "Provider Obligations"),),
    "deployer": (_article(26, "Deployer Obligations"),),
    "importer": (_article(23, "Importer Obligations"),),
    "distributor": (_article(24, "Distributor Obligations"),),
}


@dataclass(frozen=True)
class Answers:
    app_name: str
    role: str
    system_type: str
    gpai_systemic: str | None
    prohibited: tuple[str, ...]
    annex1: str
    annex3: tuple[str, ...]
    transparency: tuple[str, ...]
    scope: str

    @property
    def systemic_risk(self) -> bool:
        return self.gpai_systemic in ("yes", "unknown")


@dataclass(frozen=True)
class Results:
    app_name: str
    classification: Classification
    role: Label
    scope: Label
    system_type: Label
    references: tuple[Reference, ...]
    obligations: tuple[Obligation, ...]
    rows: tuple[Row, ...]


def parse_answers(data: Any) -> Answers:
    """Check posted answers against what the questionnaire can send."""

    if not isinstance(data, dict):
        raise InvalidAnswersError("answers must be an object")
    if set(data) != {"app_name", *SINGLE_CHOICE, *MULTIPLE_CHOICE}:
        raise InvalidAnswersError("answers are missing or unknown")
    checked: dict[str, Any] = {"app_name": _name(data["app_name"])}
    for key, choices in SINGLE_CHOICE.items():
        value = data[key]
        if key == "gpai_systemic" and value is None and data["system_type"] != "gpai":
            checked[key] = None  # only asked about a general-purpose model
            continue
        if not isinstance(value, str) or value not in choices:
            raise InvalidAnswersError(f"unknown answer to {key}")
        checked[key] = value
    for key, choices in MULTIPLE_CHOICE.items():
        checked[key] = _several(key, data[key], choices)
    return Answers(**checked)


def _name(value: Any) -> str:
    if not isinstance(value, str) or not value.isprintable():
        raise InvalidAnswersError("the application name must be one line of text")
    name = value.strip()
    if not 0 < len(name) <= MAX_NAME_LENGTH:
        raise InvalidAnswersError("the application name is empty or too long")
    return name


def _several(key: str, value: Any, choices: dict[str, str]) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise InvalidAnswersError(f"no answer to {key}")
    if any(not isinstance(item, str) or item not in choices for item in value):
        raise InvalidAnswersError(f"unknown answer to {key}")
    if len(set(value)) != len(value) or (NONE in value and len(value) > 1):
        raise InvalidAnswersError(f"contradicting answers to {key}")
    return tuple(value)


def evaluate(answers: Answers) -> Results:
    """Work out the class, the legal references and the obligations."""

    classification = classify(answers)
    return Results(
        app_name=answers.app_name,
        classification=classification,
        role=ROLES[answers.role],
        scope=SCOPES[answers.scope],
        system_type=SYSTEM_TYPES[answers.system_type],
        references=_references(answers, classification),
        obligations=_obligations(answers, classification),
        rows=_rows(answers, classification),
    )


def classify(answers: Answers) -> Classification:
    return CLASSIFICATIONS[_level(answers)]


def _level(answers: Answers) -> str:
    is_gpai = answers.system_type == "gpai"
    if answers.scope in ("military", "private"):
        return "not-applicable"
    if answers.scope == "research":
        return "research"
    if answers.system_type == "not_ai":
        return "not-ai"
    if answers.prohibited != (NONE,):
        return "prohibited"
    if answers.annex1 != NONE or answers.annex3 != (NONE,):
        return "high-risk-gpai" if is_gpai else "high-risk"
    if is_gpai:
        return "gpai-systemic" if answers.systemic_risk else "gpai"
    return "minimal-risk" if answers.transparency == (NONE,) else "limited-risk"


def _references(answers: Answers, found: Classification) -> tuple[Reference, ...]:
    references = [*_KIND_REFERENCES.get(found.kind, ())]
    if answers.transparency != (NONE,):
        references.append(_article(50, "Transparency Obligations"))
    references.append(_article(2, "Scope & Applicability"))
    references.append(_article(3, "Definitions"))
    references.extend(_ROLE_REFERENCES.get(answers.role, ()))
    return tuple(references)


def _obligations(answers: Answers, found: Classification) -> tuple[Obligation, ...]:
    obligations: list[Obligation] = []
    if found.kind == "prohibited":
        obligations.extend(_PROHIBITED)
    if found.kind == "high-risk":
        obligations.extend(_HIGH_RISK.get(answers.role, ()))
    if found.kind == "gpai" and answers.role == "provider":
        obligations.extend(_GPAI)
        if answers.systemic_risk:
            obligations.extend(_GPAI_SYSTEMIC)
    obligations.extend(
        obligation
        for trigger, obligation in _TRANSPARENCY.items()
        if trigger in answers.transparency
    )
    if found.kind == "minimal-risk":
        obligations.extend(_MINIMAL)
    if found.kind not in ("not-applicable", "not-ai"):
        obligations.append(_LITERACY)
    return tuple(obligations) or (_NO_OBLIGATIONS,)


def _rows(answers: Answers, found: Classification) -> tuple[Row, ...]:
    rows = [
        Row("Application Name", answers.app_name),
        Row("Risk Classification", found.name),
        Row("Your Role", ROLES[answers.role].summary),
        Row("AI System Type", SYSTEM_TYPES[answers.system_type].summary),
    ]
    if answers.system_type == "gpai":
        systemic = GPAI_SYSTEMIC.get(answers.gpai_systemic or "", UNKNOWN)
        rows.append(Row("GPAI Systemic Risk", systemic))
    rows += [
        Row("Deployment Scope", SCOPES[answers.scope].summary),
        Row("Prohibited Practices", _names(answers.prohibited, PROHIBITED)),
        Row("Regulated Product (Annex I)", ANNEX_1[answers.annex1]),
        Row("High-Risk Domain (Annex III)", _names(answers.annex3, ANNEX_3)),
        Row("Transparency Triggers", _names(answers.transparency, TRANSPARENCY)),
    ]
    return tuple(rows)


def _names(chosen: tuple[str, ...], choices: dict[str, str]) -> str:
    return ", ".join(choices[item] for item in chosen)
