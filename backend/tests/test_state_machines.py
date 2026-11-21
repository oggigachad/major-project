"""Unit tests for explicit domain Finite State Machines (FSMs)."""

import pytest

from app.core.guards import ApiError
from app.core.state_machines import (
    ASSESSMENT_STATUS_FSM,
    CANDIDATE_STAGE_FSM,
    INTERVIEW_STATUS_FSM,
    MEMBERSHIP_STATUS_FSM,
    next_candidate_stage,
)


def test_candidate_stage_fsm_valid_and_invalid_transitions():
    assert next_candidate_stage("SCREENING") == "ASSESSMENT"
    assert next_candidate_stage("ASSESSMENT") == "INTERVIEW"
    assert next_candidate_stage("INTERVIEW") == "OFFER"
    assert next_candidate_stage("OFFER") == "HIRED"

    assert CANDIDATE_STAGE_FSM.transition("ASSESSMENT", "REJECTED") == "REJECTED"
    assert CANDIDATE_STAGE_FSM.transition("REJECTED", "SCREENING") == "SCREENING"

    with pytest.raises(ApiError) as exc_info:
        next_candidate_stage("HIRED")
    assert exc_info.value.status_code == 409

    with pytest.raises(ApiError) as exc_skip:
        CANDIDATE_STAGE_FSM.transition("SCREENING", "HIRED")
    assert exc_skip.value.status_code == 409


def test_assessment_status_fsm():
    assert ASSESSMENT_STATUS_FSM.transition("SCHEDULED", "IN_PROGRESS") == "IN_PROGRESS"
    assert ASSESSMENT_STATUS_FSM.transition("IN_PROGRESS", "COMPLETED") == "COMPLETED"
    assert ASSESSMENT_STATUS_FSM.transition("IN_PROGRESS", "INVALIDATED") == "INVALIDATED"
    assert ASSESSMENT_STATUS_FSM.transition("SCHEDULED", "EXPIRED") == "EXPIRED"

    for terminal in ("COMPLETED", "INVALIDATED", "EXPIRED"):
        with pytest.raises(ApiError) as exc:
            ASSESSMENT_STATUS_FSM.transition(terminal, "IN_PROGRESS")
        assert exc.value.status_code == 409


def test_interview_status_fsm():
    assert INTERVIEW_STATUS_FSM.transition("READY", "IN_PROGRESS") == "IN_PROGRESS"
    assert INTERVIEW_STATUS_FSM.transition("IN_PROGRESS", "COMPLETED") == "COMPLETED"
    assert INTERVIEW_STATUS_FSM.transition("READY", "EXPIRED") == "EXPIRED"

    with pytest.raises(ApiError) as exc:
        INTERVIEW_STATUS_FSM.transition("COMPLETED", "IN_PROGRESS")
    assert exc.value.status_code == 409


def test_membership_status_fsm():
    assert MEMBERSHIP_STATUS_FSM.transition("PENDING", "APPROVED") == "APPROVED"
    assert MEMBERSHIP_STATUS_FSM.transition("PENDING", "REJECTED") == "REJECTED"
    assert MEMBERSHIP_STATUS_FSM.transition("APPROVED", "REJECTED") == "REJECTED"
    assert MEMBERSHIP_STATUS_FSM.transition("REJECTED", "APPROVED") == "APPROVED"

    with pytest.raises(ApiError) as exc:
        MEMBERSHIP_STATUS_FSM.transition("PENDING", "PENDING")
    assert exc.value.status_code == 409
