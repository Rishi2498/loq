"""Guard: production Planner prompt must stay compact.

The ~12k-character prompt filled the model's context window and caused
multi-minute stalls; the proven compact prompt is ~2k characters.
"""
from services.prompt_service import PromptService

# Well above the ~2k compact prompt, far below the ~12k regression.
SYSTEM_CHAR_CEILING = 4000


def test_planner_system_prompt_stays_compact():
    system = PromptService().planner()
    assert len(system) < SYSTEM_CHAR_CEILING


def test_planner_prompt_has_exact_contract():
    system = PromptService().planner()
    for required in (
        '"request_type"',
        '"phases"',
        '"depends_on"',
        "JSON only",
    ):
        assert required in system
