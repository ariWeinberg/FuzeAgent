"""Focused contract and ownership checks for the runtime A2A registry."""

import json
from pathlib import Path

from services.orchestrator.a2a_registry import _identity_matches, _registration_error

REPO_ROOT = Path(__file__).resolve().parents[3]
REGISTRATION_EXAMPLE = (
    REPO_ROOT
    / "agent-templates/contracts/a2a/v1/examples/registration/fuzeplan.tenant-registration.json"
)


def test_registration_example_matches_frozen_contract_and_card_profile():
    body = json.loads(REGISTRATION_EXAMPLE.read_text(encoding="utf-8"))
    assert _registration_error(body) is None


def test_registration_identity_binds_full_or_bare_repo_claim_to_own_tenant():
    assert _identity_matches("FuzePlan", "FuzePlan", "izzywdev/FuzePlan")
    assert _identity_matches("izzywdev/FuzePlan", "FuzePlan", "izzywdev/FuzePlan")
    assert not _identity_matches("FuzePlan", "FuzeFront", "izzywdev/FuzePlan")
    assert not _identity_matches("FuzePlan", "FuzePlan", "other/FuzeFront")
    assert not _identity_matches(
        "izzywdev/FuzePlan", "FuzePlan", "other/FuzePlan"
    )


def test_invalid_card_or_missing_execution_policy_is_rejected():
    body = json.loads(REGISTRATION_EXAMPLE.read_text(encoding="utf-8"))
    body["card"]["supportedInterfaces"][0]["tenant"] = "FuzeFront"
    assert _registration_error(body) is not None

    body = json.loads(REGISTRATION_EXAMPLE.read_text(encoding="utf-8"))
    del body["authz"]
    assert _registration_error(body) is not None
