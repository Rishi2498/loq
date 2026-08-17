from automation.action_planner import ActionPlanner


def test_action_planner():

    planner = ActionPlanner()

    tasks = planner.plan(

        "Open VS Code",

        {},

    )

    assert len(tasks) > 0