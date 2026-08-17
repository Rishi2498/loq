import json


def safe_json_load(content: str):

    try:

        return json.loads(content)

    except json.JSONDecodeError as e:

        raise RuntimeError(
            f"Invalid JSON returned by LLM\n{e}"
        )