"""Cloud Sovereignty: the questions, their scoring and the advice.

The page, its results and the PDF all use this module, so they cannot differ.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, NamedTuple

from .answers import InvalidAnswersError


class Question(NamedTuple):
    id: str
    text: str
    hint: str
    critical: bool  # counts twice
    icon: str  # of the advice
    advice: str


class Dimension(NamedTuple):
    number: int
    label: str
    icon: str
    color: str
    questions: tuple[Question, ...]


class SealLevel(NamedTuple):
    level: int
    name: str
    color: str
    lowest: int  # percentage from which this level applies
    description: str


HIGHEST_SCORE = 2
MAX_RECOMMENDATIONS = 10
# Advice on questions that are not critical only fills up a short list.
_FILL_UP_TO = 8

DIMENSIONS = (
    Dimension(
        number=1,
        label="Legal & Regulatory",
        icon="⚖️",
        color="#60a5fa",
        questions=(
            Question(
                id="L1",
                text=(
                    "Is the cloud provider incorporated and headquartered under "
                    "EU/EEA law, with no ultimate parent company domiciled outside "
                    "the EU/EEA?"
                ),
                hint="Check corporate registry and group structure.",
                critical=True,
                icon="🏛️",
                advice=(
                    "Verify full EU incorporation and eliminate non-EU parent "
                    "company control. Engage legal counsel to restructure group "
                    "ownership if needed."
                ),
            ),
            Question(
                id="L2",
                text=(
                    "Are all data centers physically located within EU/EEA "
                    "territory, with a contractual guarantee of no data transfers "
                    "outside?"
                ),
                hint="Review DPA and data processing schedules.",
                critical=True,
                icon="📍",
                advice=(
                    "Require contractual data residency guarantees limiting all "
                    "processing to EU/EEA data centres. Validate through technical "
                    "geo-fencing."
                ),
            ),
            Question(
                id="L3",
                text=(
                    "Is the provider demonstrably free from foreign legislation "
                    "that could compel disclosure of EU data (e.g., US CLOUD Act, "
                    "FISA 702, Chinese NSL)?"
                ),
                hint="Legal opinion or sovereignty declaration required.",
                critical=True,
                icon="🔒",
                advice=(
                    "Obtain a formal legal opinion confirming freedom from "
                    "extra-territorial foreign laws. Consider providers with "
                    "dedicated EU sovereign cloud offerings."
                ),
            ),
            Question(
                id="L4",
                text=(
                    "Does the provider offer a GDPR-compliant Data Processing "
                    "Agreement (DPA) with binding data residency guarantees?"
                ),
                hint="Standard Contractual Clauses alone are insufficient.",
                critical=False,
                icon="📄",
                advice=(
                    "Execute a GDPR-compliant DPA with explicit EU data residency "
                    "and sub-processor flow restrictions."
                ),
            ),
            Question(
                id="L5",
                text=(
                    "Is the provider certified or in scope for an EU-recognised "
                    "cloud cybersecurity certification (e.g., EUCS, BSI C5, "
                    "SecNumCloud)?"
                ),
                hint="EUCS High level is the gold standard for EU institutions.",
                critical=False,
                icon="🏅",
                advice=(
                    "Prioritise providers with EUCS High certification or "
                    "equivalent BSI C5 / SecNumCloud attestation."
                ),
            ),
            Question(
                id="L6",
                text=(
                    "Does the provider comply with the NIS2 Directive requirements "
                    "as an essential or important entity?"
                ),
                hint="Self-declaration or third-party attestation.",
                critical=False,
                icon="🛡️",
                advice=(
                    "Confirm NIS2 compliance status and request evidence of "
                    "incident reporting obligations being met."
                ),
            ),
            Question(
                id="L7",
                text=(
                    "Are all dispute resolution mechanisms, SLAs, and governing law"
                    " clauses enforceable under EU/EEA jurisdiction?"
                ),
                hint="Check master agreement jurisdiction clause.",
                critical=False,
                icon="⚖️",
                advice=(
                    "Renegotiate governing law and jurisdiction clauses to EU "
                    "courts with full enforceability."
                ),
            ),
            Question(
                id="L8",
                text=(
                    "Does the provider maintain binding contractual commitments "
                    "preventing non-EU law enforcement access to customer data "
                    "without prior EU judicial review?"
                ),
                hint='"Judicial redress" clauses and transparency reports.',
                critical=True,
                icon="🔐",
                advice=(
                    'Embed "judicial redress" clauses requiring EU judicial review '
                    "before any government disclosure."
                ),
            ),
            Question(
                id="L9",
                text=(
                    "Does the provider have relevant sector-specific compliance "
                    "certifications (e.g., ISAE 3402, ISO 27001, eIDAS) applicable "
                    "to your industry?"
                ),
                hint="Align to your sector's regulatory requirements.",
                critical=False,
                icon="📋",
                advice=(
                    "Map provider certifications against your sector regulatory "
                    "requirements and identify gaps."
                ),
            ),
            Question(
                id="L10",
                text=(
                    "Does the provider publish regular transparency reports "
                    "disclosing government requests and their legal basis?"
                ),
                hint="Annual reporting with aggregated statistics at minimum.",
                critical=False,
                icon="📊",
                advice=(
                    "Request annual government request transparency reports as a "
                    "contractual obligation."
                ),
            ),
        ),
    ),
    Dimension(
        number=2,
        label="Operational",
        icon="🛠️",
        color="#06b6d4",
        questions=(
            Question(
                id="O1",
                text=(
                    "Is the infrastructure operated exclusively by "
                    "EU-resident/national staff with no remote access rights "
                    "granted to personnel in non-EU jurisdictions?"
                ),
                hint="HR records, access policy, and role-based access controls.",
                critical=True,
                icon="👥",
                advice=(
                    "Require contractual staff geography restrictions ensuring all "
                    "operations are EU-resident personnel only."
                ),
            ),
            Question(
                id="O2",
                text=(
                    "Are privileged administrative operations restricted to "
                    "EU-based personnel under documented least-privilege policies?"
                ),
                hint="PAM (Privileged Access Management) controls in scope.",
                critical=True,
                icon="🔑",
                advice=(
                    "Implement and audit Privileged Access Management (PAM) "
                    "controls limiting admin access to EU staff."
                ),
            ),
            Question(
                id="O3",
                text=(
                    "Does the customer retain full control over encryption key "
                    "management (BYOK or BYOE), with no provider access to "
                    "plaintext data?"
                ),
                hint=(
                    "HSM-backed key management under customer control is best "
                    "practice."
                ),
                critical=True,
                icon="🗝️",
                advice=(
                    "Implement Bring-Your-Own-Key (BYOK) or "
                    "Bring-Your-Own-Encryption (BYOE) with HSM-backed key "
                    "management under your control."
                ),
            ),
            Question(
                id="O4",
                text=(
                    "Does the provider offer tamper-evident, comprehensive audit "
                    "logs of all access to customer data including internal "
                    "provider access?"
                ),
                hint=(
                    "Logs must be retained, immutable, and exportable by the "
                    "customer."
                ),
                critical=False,
                icon="📝",
                advice=(
                    "Enable immutable audit logging of all data access events; "
                    "ensure logs are exportable and retained by you."
                ),
            ),
            Question(
                id="O5",
                text=(
                    "Does the provider support independent audits by EU-accredited "
                    "third-party auditors at the customer's request?"
                ),
                hint="Right-to-audit clause in contract.",
                critical=False,
                icon="🔍",
                advice=(
                    "Include a right-to-audit clause covering sovereignty controls,"
                    " exercisable annually with EU-accredited auditors."
                ),
            ),
            Question(
                id="O6",
                text=(
                    "Can the provider demonstrate isolated or air-gapped deployment"
                    " options for highly sensitive workloads?"
                ),
                hint=(
                    "Dedicated hardware, single-tenant environments, or private "
                    "regions."
                ),
                critical=False,
                icon="🏗️",
                advice=(
                    "Evaluate availability of dedicated, single-tenant, or "
                    "physically isolated infrastructure options for sensitive "
                    "workloads."
                ),
            ),
            Question(
                id="O7",
                text=(
                    "Is critical incident response and support delivered "
                    "exclusively by EU-based personnel within contractually "
                    "guaranteed timeframes?"
                ),
                hint="P1/P2 SLA response by EU-resident staff.",
                critical=False,
                icon="🚨",
                advice=(
                    "Require SLA guarantees that critical incident response is "
                    "handled by EU-based support staff."
                ),
            ),
            Question(
                id="O8",
                text=(
                    "Does the provider have a documented, regularly tested Business"
                    " Continuity Plan (BCP) and Disaster Recovery Plan (DRP) within"
                    " EU territory?"
                ),
                hint="Annual DR tests with results available to customers.",
                critical=False,
                icon="♻️",
                advice=(
                    "Obtain and review BCP/DRP documentation; verify multi-region "
                    "EU failover capability."
                ),
            ),
            Question(
                id="O9",
                text=(
                    "Can the customer independently verify sovereignty compliance "
                    "through technical means (e.g., network flow monitoring, key "
                    "usage logs)?"
                ),
                hint="Verification must not rely solely on provider claims.",
                critical=False,
                icon="🔭",
                advice=(
                    "Deploy technical monitoring (SIEM, network flow analysis) to "
                    "independently verify data residency and access patterns."
                ),
            ),
            Question(
                id="O10",
                text=(
                    "Does the provider publish a detailed security architecture "
                    "document covering EU data residency enforcement at the "
                    "infrastructure level?"
                ),
                hint="Design documentation reviewed by accredited auditor.",
                critical=False,
                icon="📐",
                advice=(
                    "Request architecture documentation reviewed by an accredited "
                    "EU security auditor."
                ),
            ),
        ),
    ),
    Dimension(
        number=3,
        label="Technical",
        icon="🔗",
        color="#8b5cf6",
        questions=(
            Question(
                id="T1",
                text=(
                    "Does the provider expose services through open, interoperable "
                    "APIs based on EU or international open standards (e.g., ETSI, "
                    "ISO, W3C)?"
                ),
                hint="Evaluate whether proprietary API lock-in exists.",
                critical=True,
                icon="🌐",
                advice=(
                    "Evaluate open API compliance and document proprietary API "
                    "dependencies that create lock-in risk."
                ),
            ),
            Question(
                id="T2",
                text=(
                    "Can customer data be exported at any time in open, "
                    "non-proprietary formats without provider assistance or "
                    "additional fees?"
                ),
                hint="Self-service data portability is required by EU Data Act.",
                critical=True,
                icon="📦",
                advice=(
                    "Test self-service data export in open formats (CSV, JSON, SQL,"
                    " Parquet) and confirm EU Data Act compliance."
                ),
            ),
            Question(
                id="T3",
                text=(
                    "Does the provider support workload portability — can "
                    "applications be migrated to another EU cloud provider without "
                    "substantial rework?"
                ),
                hint="Container standards (OCI), Kubernetes conformance, etc.",
                critical=True,
                icon="🚀",
                advice=(
                    "Define a workload portability architecture using OCI "
                    "containers and Kubernetes to enable provider migration."
                ),
            ),
            Question(
                id="T4",
                text=(
                    "Are all core technology components based on open-source or "
                    "vendor-neutral technologies, with no undisclosed proprietary "
                    "dependencies?"
                ),
                hint="Software Bill of Materials (SBOM) should be available.",
                critical=False,
                icon="📂",
                advice=(
                    "Request a full Software Bill of Materials (SBOM) and conduct "
                    "dependency analysis for non-EU-controlled components."
                ),
            ),
            Question(
                id="T5",
                text=(
                    "Is end-to-end encryption deployed as the default, with "
                    "customer-managed keys and independently audited cryptographic "
                    "implementations?"
                ),
                hint="FIPS 140-2/3 validated modules preferred.",
                critical=False,
                icon="🔐",
                advice=(
                    "Enforce end-to-end encryption with FIPS 140-2/3 validated "
                    "modules and customer-controlled keys as baseline."
                ),
            ),
            Question(
                id="T6",
                text=(
                    "Does the provider participate in EU cloud interoperability "
                    "initiatives such as GAIA-X or EUCS working groups?"
                ),
                hint="Active participation and published node certificates.",
                critical=False,
                icon="🤝",
                advice=(
                    "Favour GAIA-X compliant providers with published Gaia-X "
                    "Self-Descriptions and valid trust anchor certificates."
                ),
            ),
            Question(
                id="T7",
                text=(
                    "Is the software supply chain demonstrably free from components"
                    " controlled by non-EU entities that could introduce backdoors "
                    "or forced access?"
                ),
                hint="SBOM analysis and third-party supply chain audit.",
                critical=True,
                icon="⛓️",
                advice=(
                    "Conduct a supply chain risk assessment; avoid components from "
                    "jurisdictions with mandatory backdoor laws."
                ),
            ),
            Question(
                id="T8",
                text=(
                    "Does the provider support geo-fencing controls allowing "
                    "customers to enforce data residency at a technical level, not "
                    "only contractually?"
                ),
                hint=(
                    "Technical enforcement (network policies, IAM restrictions) is "
                    "required."
                ),
                critical=False,
                icon="🗺️",
                advice=(
                    "Implement technical geo-fencing at the platform level (IAM "
                    "policies, network controls) to enforce data residency "
                    "automatically."
                ),
            ),
            Question(
                id="T9",
                text=(
                    "Is the source code of the cloud platform (at least the "
                    "sovereignty-critical components) auditable by accredited EU "
                    "parties?"
                ),
                hint="Open source or source code escrow arrangements.",
                critical=False,
                icon="👁️",
                advice=(
                    "Request source code escrow arrangements or open-source access "
                    "for sovereignty-critical platform components."
                ),
            ),
            Question(
                id="T10",
                text=(
                    "Does the provider maintain a published security baseline and "
                    "patch management process with response SLAs aligned to EU CERT"
                    " requirements?"
                ),
                hint="CVE response times aligned to ENISA good practices.",
                critical=False,
                icon="🩹",
                advice=(
                    "Validate patch management SLAs align to ENISA good practices "
                    "(critical CVEs patched within 72h)."
                ),
            ),
        ),
    ),
    Dimension(
        number=4,
        label="Strategic & Governance",
        icon="🏛️",
        color="#10b981",
        questions=(
            Question(
                id="S1",
                text=(
                    "Is the ultimate beneficial ownership (UBO) of the provider "
                    "exclusively controlled by EU or EEA entities with no "
                    "significant non-EU shareholders?"
                ),
                hint=">50% EU beneficial ownership; registry check required.",
                critical=True,
                icon="🏢",
                advice=(
                    "Commission Ultimate Beneficial Ownership (UBO) analysis; "
                    "require structural EU control as a procurement gate."
                ),
            ),
            Question(
                id="S2",
                text=(
                    "Does the provider have a published, board-approved Cloud "
                    "Sovereignty Roadmap with measurable targets and public "
                    "reporting?"
                ),
                hint="Annual progress report against roadmap milestones.",
                critical=False,
                icon="🗺️",
                advice=(
                    "Request a published sovereignty roadmap with measurable "
                    "targets and commit to annual provider reviews."
                ),
            ),
            Question(
                id="S3",
                text=(
                    "Is the provider's executive management and board of directors "
                    "entirely free from appointment rights, veto powers, or "
                    "influence by non-EU governments?"
                ),
                hint="Articles of association and shareholder agreements to review.",
                critical=True,
                icon="👤",
                advice=(
                    "Review articles of association and shareholder agreements for "
                    "non-EU government influence rights or veto powers."
                ),
            ),
            Question(
                id="S4",
                text=(
                    "Does the provider have a dedicated Chief Sovereignty Officer "
                    "or equivalent governance function responsible for sovereignty "
                    "compliance?"
                ),
                hint="Evidenced by organisational chart and job description.",
                critical=False,
                icon="🎓",
                advice=(
                    "Request evidence of a dedicated sovereignty governance "
                    "function (CSO or equivalent) within the provider organisation."
                ),
            ),
            Question(
                id="S5",
                text=(
                    "Does the provider have a documented and publicly verifiable "
                    "track record of refusing or legally challenging "
                    "extra-jurisdictional government access requests?"
                ),
                hint="Court cases, published refusals, transparency reports.",
                critical=True,
                icon="⚔️",
                advice=(
                    "Ask the provider for evidence of legal challenges to foreign "
                    "government access requests; include contractual commitment to "
                    "notify you of any such requests."
                ),
            ),
            Question(
                id="S6",
                text=(
                    "Is the provider financially independent from non-EU parent "
                    "companies, ensuring continuity cannot be disrupted by foreign "
                    "commercial or political decisions?"
                ),
                hint=(
                    "Audited standalone financials; no cross-default clauses to "
                    "non-EU parents."
                ),
                critical=False,
                icon="💰",
                advice=(
                    "Review provider financials for dependency on non-EU parent "
                    "company funding or cross-default clauses."
                ),
            ),
            Question(
                id="S7",
                text=(
                    "Does the contract provide strong protections against "
                    "unilateral changes that could reduce sovereignty posture, with"
                    " customer right-to-exit?"
                ),
                hint="Material adverse change clause with 12-month notice minimum.",
                critical=False,
                icon="🚪",
                advice=(
                    "Negotiate material adverse change and right-to-exit clauses "
                    "triggered by sovereignty posture reduction."
                ),
            ),
            Question(
                id="S8",
                text=(
                    "Does the provider actively engage in EU policy and standards "
                    "development (EC working groups, ENISA, ETSI, CEN/CENELEC)?"
                ),
                hint="Active membership and documented contributions.",
                critical=False,
                icon="🗣️",
                advice=(
                    "Prefer providers actively shaping EU standards — check ETSI, "
                    "ENISA, and CEN/CENELEC membership lists."
                ),
            ),
            Question(
                id="S9",
                text=(
                    "Is there a contractually guaranteed, technically feasible exit"
                    " strategy allowing full data retrieval and migration within a "
                    "defined timeframe?"
                ),
                hint=(
                    "Exit assistance clause with at least 12 months transition "
                    "support."
                ),
                critical=True,
                icon="🏁",
                advice=(
                    "Define and contract an exit plan with at least 12 months "
                    "transition assistance and full data retrieval guarantee."
                ),
            ),
            Question(
                id="S10",
                text=(
                    "Has the provider obtained or actively pursuing EU security "
                    "clearance (e.g., applicable to classified data / public sector"
                    " critical infrastructure)?"
                ),
                hint=(
                    "National security authority clearance or equivalent "
                    "accreditation."
                ),
                critical=False,
                icon="🔒",
                advice=(
                    "For sensitive public sector workloads, require national "
                    "security clearance or BS EN ISO 27001-aligned accreditation."
                ),
            ),
        ),
    ),
)

SEAL_LEVELS = (
    SealLevel(
        level=0,
        name="Not Sovereign",
        color="#ef4444",
        lowest=0,
        description=(
            "The solution does not meet fundamental EU sovereignty requirements. "
            "Significant legal, operational, and structural gaps expose the "
            "organisation to non-EU jurisdiction risks. Immediate remediation is "
            "required before procurement or use for sensitive workloads."
        ),
    ),
    SealLevel(
        level=1,
        name="Basic",
        color="#f97316",
        lowest=20,
        description=(
            "Minimal sovereignty requirements are met. Core data residency may be "
            "covered, but legal exposure, operational gaps, and technical lock-in "
            "remain. Suitable only for non-sensitive, non-regulated workloads "
            "pending improvement."
        ),
    ),
    SealLevel(
        level=2,
        name="Standard",
        color="#f59e0b",
        lowest=40,
        description=(
            "Core sovereignty requirements are addressed. The solution demonstrates"
            " reasonable EU alignment but lacks depth in one or more dimensions. "
            "Suitable for general business workloads with residual risk accepted by"
            " management."
        ),
    ),
    SealLevel(
        level=3,
        name="Enhanced",
        color="#3b82f6",
        lowest=60,
        description=(
            "Strong sovereignty posture across most dimensions. The solution is "
            "well-aligned to EU requirements and suitable for sensitive workloads. "
            "Remaining gaps should be tracked via a remediation plan with clear "
            "timelines."
        ),
    ),
    SealLevel(
        level=4,
        name="Full",
        color="#10b981",
        lowest=76,
        description=(
            "Maximum sovereignty assurance. The solution meets or exceeds all EU "
            "Cloud Sovereignty Framework criteria. Suitable for critical "
            "infrastructure, classified data, and EU institutional use. Maintain "
            "posture through regular re-assessment."
        ),
    ),
)


@dataclass(frozen=True)
class DimensionScore:
    dimension: Dimension
    percentage: int


@dataclass(frozen=True)
class Recommendation:
    question: Question
    priority: str


@dataclass(frozen=True)
class Results:
    scores: tuple[DimensionScore, ...]
    total: int
    highest: int
    percentage: int
    seal: SealLevel
    recommendations: tuple[Recommendation, ...]


def parse_answers(data: Any) -> dict[str, int]:
    """Check posted answers: question id -> 0, 1 or 2. Unanswered questions may be left out."""

    if not isinstance(data, dict):
        raise InvalidAnswersError("answers must be an object")
    known = {question.id for dimension in DIMENSIONS for question in dimension.questions}
    for question_id, score in data.items():
        if question_id not in known:
            raise InvalidAnswersError("unknown question")
        if type(score) is not int or not 0 <= score <= HIGHEST_SCORE:
            raise InvalidAnswersError("a score must be 0, 1 or 2")
    return dict(data)


def evaluate(answers: dict[str, int]) -> Results:
    """Score checked answers; an unanswered question scores 0."""

    scores = []
    total = highest = 0
    for dimension in DIMENSIONS:
        reached = sum(answers.get(q.id, 0) * _weight(q) for q in dimension.questions)
        possible = sum(HIGHEST_SCORE * _weight(q) for q in dimension.questions)
        scores.append(DimensionScore(dimension, _percentage(reached, possible)))
        total += reached
        highest += possible
    percentage = _percentage(total, highest)
    seal = next(level for level in reversed(SEAL_LEVELS) if percentage >= level.lowest)
    return Results(tuple(scores), total, highest, percentage, seal, _recommendations(answers))


def _recommendations(answers: dict[str, int]) -> tuple[Recommendation, ...]:
    critical, other = [], []
    for dimension in DIMENSIONS:
        for question in dimension.questions:
            score = answers.get(question.id, 0)
            if question.critical and score < HIGHEST_SCORE:
                critical.append(Recommendation(question, "medium" if score else "high"))
            elif not question.critical and score == 0:
                other.append(Recommendation(question, "medium"))
    chosen = critical + other[: max(0, _FILL_UP_TO - len(critical))]
    return tuple(chosen[:MAX_RECOMMENDATIONS])


def _weight(question: Question) -> int:
    return 2 if question.critical else 1


def _percentage(reached: int, possible: int) -> int:
    return math.floor(reached / possible * 100 + 0.5)
