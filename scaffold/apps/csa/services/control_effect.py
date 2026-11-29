"""How linked controls lower a residual likelihood or impact.

Decisions 20261129-1301 and 20261129-1305: a control lowers the residual
likelihood (Govern, Identify, Protect, Detect) or impact (Respond, Recover)
by 0, 1 or 2, taken from its newest *reviewed* D/E/OE self-assessment. Per axis
the strongest single control counts, and a residual never drops below 1.

Pure CSA logic: threat and risk call it, it never imports them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ..models import (
    LIKELIHOOD_FUNCTIONS,
    Assessment,
    AssessmentMode,
    AssessmentStatus,
    AssessmentTemplate,
    Control,
)


def deoe_level(control: Control) -> int:
    """Return 2 (D+E+OE), 1 (D+E) or 0 from the newest reviewed D/E/OE assessment.

    The answers cascade: counting stops at the first aspect that is not "yes".
    No reviewed D/E/OE assessment (or only standard-mode ones) gives 0.
    """

    assessment = (
        Assessment.query.join(AssessmentTemplate)
        .filter(
            AssessmentTemplate.control_id == control.id,
            Assessment.mode == AssessmentMode.DEOE,
            Assessment.status == AssessmentStatus.REVIEWED,
        )
        .order_by(Assessment.reviewed_at.desc(), Assessment.id.desc())
        .first()
    )
    if assessment is None:
        return 0
    met = {response.dimension.value: response.is_met is True for response in assessment.responses}
    if not (met.get("design") and met.get("existence")):
        return 0
    return 2 if met.get("operating_effectiveness") else 1


@dataclass(frozen=True)
class ControlEffect:
    """Reduction per axis plus the control that gave it (for the breakdown panel)."""

    applies: bool = False  # True when any linked control has a function
    likelihood_reduction: int = 0
    impact_reduction: int = 0
    likelihood_source: Control | None = None
    impact_source: Control | None = None


def control_effect(controls: Iterable[Control]) -> ControlEffect:
    """Return the strongest reduction per axis over the given controls."""

    applies = False
    best: dict[str, tuple[int, Control | None]] = {"likelihood": (0, None), "impact": (0, None)}
    for control in controls:
        if control.function is None:
            continue
        applies = True
        axis = "likelihood" if control.function in LIKELIHOOD_FUNCTIONS else "impact"
        level = deoe_level(control)
        # The first control on an axis is kept as source even at 0, so the
        # panel can say "Protect control X: no reviewed D/E/OE assessment".
        if best[axis][1] is None or level > best[axis][0]:
            best[axis] = (level, control)
    return ControlEffect(
        applies=applies,
        likelihood_reduction=best["likelihood"][0],
        impact_reduction=best["impact"][0],
        likelihood_source=best["likelihood"][1],
        impact_source=best["impact"][1],
    )


def apply_reduction(inherent: int, reduction: int) -> int:
    """Lower ``inherent`` by ``reduction`` but never below the lowest level (1)."""

    return max(1, inherent - reduction)
