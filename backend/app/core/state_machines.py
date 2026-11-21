"""Explicit Finite State Machines (FSMs) for EvalixAI domain lifecycles.

Centralizes valid states, terminal states, and allowed transitions for:
1. Candidate pipeline stage (`CANDIDATE_STAGE_FSM`)
2. Assessment lifecycle (`ASSESSMENT_STATUS_FSM`)
3. Interview session lifecycle (`INTERVIEW_STATUS_FSM`)
4. Company recruiter membership (`MEMBERSHIP_STATUS_FSM`)
"""

from typing import Dict, FrozenSet, Optional, Tuple

from app.core.guards import ApiError


class StateMachine:
    """Explicit transition-table state machine with strict validation."""

    def __init__(
        self,
        name: str,
        transitions: Dict[str, FrozenSet[str]],
        terminal_states: Optional[FrozenSet[str]] = None,
    ) -> None:
        self.name = name
        self.transitions = transitions
        self.states: FrozenSet[str] = frozenset(transitions.keys())
        self.terminal_states: FrozenSet[str] = terminal_states or frozenset(
            s for s, targets in transitions.items() if not targets
        )

    def normalize(self, state: Optional[str]) -> str:
        return (state or "").strip().upper()

    def is_valid_state(self, state: Optional[str]) -> bool:
        return self.normalize(state) in self.states

    def can_transition(self, current: Optional[str], target: Optional[str]) -> bool:
        cur = self.normalize(current)
        tgt = self.normalize(target)
        if cur not in self.states or tgt not in self.states:
            return False
        return tgt in self.transitions[cur]

    def transition(self, current: Optional[str], target: Optional[str]) -> str:
        """Validate and return the normalized target state, or raise ApiError(409)."""
        cur = self.normalize(current)
        tgt = self.normalize(target)
        if cur not in self.states:
            raise ApiError(400, f"Unknown {self.name} state: {current!r}", code="invalid_state")
        if tgt not in self.states:
            raise ApiError(400, f"Unknown {self.name} target state: {target!r}", code="invalid_state")
        if tgt not in self.transitions[cur]:
            raise ApiError(
                409,
                f"Invalid {self.name} transition from {cur} to {tgt}",
                code="invalid_transition",
            )
        return tgt


# 1. Candidate Pipeline Stage FSM
CANDIDATE_FLOW: Tuple[str, ...] = ("SCREENING", "ASSESSMENT", "INTERVIEW", "OFFER", "HIRED")

CANDIDATE_STAGE_FSM = StateMachine(
    name="candidate_stage",
    transitions={
        "SCREENING": frozenset({"ASSESSMENT", "REJECTED"}),
        "ASSESSMENT": frozenset({"INTERVIEW", "REJECTED"}),
        "INTERVIEW": frozenset({"OFFER", "REJECTED"}),
        "OFFER": frozenset({"HIRED", "REJECTED"}),
        "HIRED": frozenset(),
        "REJECTED": frozenset({"SCREENING"}),  # restore returns candidate to SCREENING
    },
    terminal_states=frozenset({"HIRED"}),
)


def next_candidate_stage(current: Optional[str]) -> str:
    """Return the next linear stage in CANDIDATE_FLOW, or raise ApiError(409) if not advanceable."""
    cur = CANDIDATE_STAGE_FSM.normalize(current) or "SCREENING"
    if cur not in CANDIDATE_FLOW:
        raise ApiError(409, f"Cannot advance candidate from {cur}", code="invalid_transition")
    idx = CANDIDATE_FLOW.index(cur)
    if idx >= len(CANDIDATE_FLOW) - 1:
        raise ApiError(409, f"Candidate is already in terminal stage {cur}", code="invalid_transition")
    return CANDIDATE_STAGE_FSM.transition(cur, CANDIDATE_FLOW[idx + 1])


# 2. Assessment Lifecycle FSM
ASSESSMENT_STATUS_FSM = StateMachine(
    name="assessment_status",
    transitions={
        "SCHEDULED": frozenset({"IN_PROGRESS", "EXPIRED"}),
        "IN_PROGRESS": frozenset({"COMPLETED", "INVALIDATED", "EXPIRED"}),
        "COMPLETED": frozenset(),
        "INVALIDATED": frozenset(),
        "EXPIRED": frozenset(),
    },
    terminal_states=frozenset({"COMPLETED", "INVALIDATED", "EXPIRED"}),
)


# 3. Interview Session Lifecycle FSM
INTERVIEW_STATUS_FSM = StateMachine(
    name="interview_status",
    transitions={
        "READY": frozenset({"IN_PROGRESS", "EXPIRED"}),
        "IN_PROGRESS": frozenset({"COMPLETED", "EXPIRED"}),
        "COMPLETED": frozenset(),
        "EXPIRED": frozenset(),
    },
    terminal_states=frozenset({"COMPLETED", "EXPIRED"}),
)


# 4. Company Recruiter Membership FSM
MEMBERSHIP_STATUS_FSM = StateMachine(
    name="company_membership",
    transitions={
        "PENDING": frozenset({"APPROVED", "REJECTED"}),
        "APPROVED": frozenset({"REJECTED"}),
        "REJECTED": frozenset({"APPROVED"}),
    },
    terminal_states=frozenset(),
)
