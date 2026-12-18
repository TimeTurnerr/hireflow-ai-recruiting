"""Offline unit tests for the RUBRIC-BE-006 score-band policy (no LLM / DB needed)."""
import pytest

from hireflow.app.graph import calibrate_score, select_score_band

STRONG = {
    "years_experience": 6,
    "profile_type": "backend_engineer",
    "has_primary_backend_stack": True,
    "has_relational_db": True,
    "has_message_broker": True,
    "has_concrete_production_evidence": True,
    "depth_signals": ["observability", "module_ownership"],
}


@pytest.mark.parametrize(
    "overrides, expected_band",
    [
        ({}, "meets_core_with_depth"),
        ({"depth_signals": ["observability", "module_ownership", "automated_testing"]},
         "meets_core_with_broad_depth"),
        ({"years_experience": 4.5, "depth_signals": ["observability", "module_ownership", "automated_testing"]},
         "meets_core_with_depth"),  # broad depth but below the preferred 5 yrs
        ({"depth_signals": ["observability"]}, "meets_core"),
        ({"years_experience": 3}, "partial"),               # L4 calibration
        ({"has_relational_db": False}, "partial"),                  # MongoDB-only
        ({"has_message_broker": False}, "partial"),                 # no broker
        ({"profile_type": "data_engineer"}, "partial"),             # adjacent role
        ({"profile_type": "devops_sre"}, "partial"),
        ({"profile_type": "fullstack_engineer", "years_experience": 3.5,
          "has_relational_db": False, "has_message_broker": False}, "partial"),  # Node/Mongo full-stack
        ({"has_concrete_production_evidence": False}, "keyword_stuffing"),
        ({"profile_type": "new_grad", "years_experience": 0.5}, "too_junior"),
        ({"profile_type": "frontend"}, "disqualifier"),
        ({"profile_type": "qa"}, "disqualifier"),
        ({"profile_type": "analyst"}, "disqualifier"),
        ({"profile_type": "non_engineering"}, "disqualifier"),
    ],
)
def test_select_score_band(overrides, expected_band):
    assert select_score_band({**STRONG, **overrides}) == expected_band


def _evaluation(score, rec, **assessment_overrides):
    return {
        "score": score,
        "recommendation": rec,
        "scoring_rationale": "LLM rationale.",
        "pillar_assessment": {**STRONG, **assessment_overrides},
    }


def test_calibrate_clamps_keyword_stuffing_down():
    out = calibrate_score(_evaluation(80, "yes", has_concrete_production_evidence=False))
    assert (out["score"], out["recommendation"], out["llm_raw_score"]) == (65, "maybe", 80)
    assert "Calibrated by RUBRIC-BE-006" in out["scoring_rationale"]


def test_calibrate_raises_floor_for_new_grad():
    out = calibrate_score(_evaluation(0, "no", profile_type="new_grad", years_experience=0.5))
    assert (out["score"], out["recommendation"]) == (20, "no")


def test_calibrate_keeps_in_band_score_untouched():
    out = calibrate_score(_evaluation(91, "strong_yes"))
    assert (out["score"], out["recommendation"]) == (91, "strong_yes")
    assert out["scoring_rationale"] == "LLM rationale."
