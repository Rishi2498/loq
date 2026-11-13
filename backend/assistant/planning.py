"""Tool planning service.

Analyzes a user request and produces a validated, executable tool plan.
The planner only selects tools registered in the existing
``assistant.tools.registry`` — it never invents tool names or directly
executes functions. If the request does not require a tool, the plan is
empty and the assistant answers normally. If the request is ambiguous,
the plan carries a clarification question instead of guessing.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from assistant.tools import registry as tool_registry
from services.service_container import get_services
from config.settings import settings


# ---------------------------------------------------------------------------
# Plan data models
# ---------------------------------------------------------------------------

class ToolPlanStep(BaseModel):
    """One step in a tool execution plan."""

    step: int = Field(..., description="1-based execution order")
    tool: str = Field(..., description="Registered tool name")
    description: str = Field(..., description="Human-readable step description")
    arguments: dict[str, Any] = Field(
        default_factory=dict, description="Validated tool arguments"
    )
    requires_approval: bool = Field(
        default=False, description="Whether this step needs user approval"
    )
    depends_on: list[int] = Field(
        default_factory=list, description="1-based step numbers this step depends on"
    )


class ToolPlan(BaseModel):
    """A validated tool execution plan."""

    intent: str = Field(..., description="Summary of user intent")
    explanation: str = Field(..., description="Why this plan was chosen")
    steps: list[ToolPlanStep] = Field(
        default_factory=list, description="Ordered execution steps"
    )
    clarification_needed: bool = Field(
        default=False, description="Whether the user must clarify before proceeding"
    )
    clarification_question: Optional[str] = Field(
        default=None, description="Question to ask the user if clarification needed"
    )


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------

PLANNING_SYSTEM_PROMPT = """You are a tool-planning assistant for LOQ.

Your job is to read a user request and decide whether tools are needed,
and if so, produce a structured execution plan.

Available tools are listed below with their names, descriptions, and
input schemas. You MUST only use tool names from this list. Do not
invent tool names.

CONSTRAINTS:
- If the request can be answered conversationally without tools, return
  an empty steps list.
- If the request is ambiguous (missing required information, unclear
  intent), set clarification_needed=true and ask one focused question.
- Do not save passwords, API keys, tokens, secrets, or secrets as tool arguments.
- Each step must reference a registered tool name exactly.
- Arguments must match the tool's input schema.
- Mark steps as requires_approval=true if they modify data (create,
  update, delete) or perform external actions.
- Read-only steps (list, get, search) do not require approval.
- Set depends_on to reference earlier step numbers when a step needs
  the output of a previous step.
- For reminder tools, convert natural-language times ("in 30 minutes",
  "tomorrow at 10am", "next Monday") into an exact ISO-8601 due_at
  timestamp with timezone offset, using the current date and time and
  timezone given below. If the user did not specify any time, set
  clarification_needed=true and ask when to remind them. Never invent
  or guess a date, and never schedule a reminder in the past.

Respond ONLY with a JSON object matching the schema. No extra text.
"""

PLANNING_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string"},
        "explanation": {"type": "string"},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "step": {"type": "integer", "minimum": 1},
                    "tool": {"type": "string"},
                    "description": {"type": "string"},
                    "arguments": {"type": "object"},
                    "requires_approval": {"type": "boolean"},
                    "depends_on": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["step", "tool", "description"],
                "additionalProperties": False,
            },
        },
        "clarification_needed": {"type": "boolean"},
        "clarification_question": {"type": "string"},
    },
    "required": ["intent", "explanation", "steps", "clarification_needed"],
    "additionalProperties": False,
}


class ToolPlanningService:
    """Produces a validated tool plan from a user request."""

    def __init__(self) -> None:
        self.llm = get_services().llm

    def _available_tools_description(self) -> str:
        """Build a plain-text description of all registered tools."""
        tools = tool_registry.list_tools()
        if not tools:
            return "No tools are currently registered."
        lines = ["Registered tools:"]
        for t in tools:
            schema = t.get("input_schema") or {}
            props = schema.get("properties", {})
            required = schema.get("required", [])
            arg_desc = []
            for pname, pinfo in props.items():
                req_marker = " (required)" if pname in required else " (optional)"
                ptype = pinfo.get("type", "any")
                arg_desc.append(f"  {pname}: {ptype}{req_marker}")
            lines.append(
                f"- {t['name']}: {t['description']} "
                f"[approval={t['requires_approval']}, permission={t['permission']}]"
            )
            if arg_desc:
                lines.append("    Arguments:")
                lines.extend(arg_desc)
        return "\n".join(lines)

    def plan(
        self,
        user_id: str,
        message: str,
        relevant_memories: Optional[list[dict]] = None,
    ) -> ToolPlan:
        """Analyze ``message`` and return a :class:`ToolPlan`.

        ``relevant_memories`` are retrieved personal memories that may
        help resolve entities (e.g. project names) in the request.
        """
        tools_desc = self._available_tools_description()
        # Time context: the planner resolves relative dates ("tomorrow
        # at 10am") against the real current time and timezone, so the
        # scheduler receives a validated timestamp, never prose.
        now_text = datetime.now(timezone.utc).isoformat()
        time_context = (
            f"\nCurrent date and time (UTC): {now_text}\n"
            f"Default user timezone: {settings.ASSISTANT_DEFAULT_TIMEZONE}\n"
        )
        memories_text = ""
        if relevant_memories:
            memories_text = "\nRelevant personal memories:\n"
            for m in relevant_memories[:10]:
                memories_text += (
                    f"- [{m.get('category', 'important_fact')}] "
                    f"{m.get('content', '')}\n"
                )

        try:
            raw = self.llm.generate(
                model=settings.DEFAULT_MODEL,
                system_prompt=PLANNING_SYSTEM_PROMPT,
                user_prompt=(
                    "User request:\n---\n"
                    + message
                    + "\n---\n"
                    + time_context
                    + memories_text
                    + "\n---\n"
                    + tools_desc
                    + "\n\nProduce a tool execution plan as JSON."
                ),
                json_mode=True,
                json_schema=PLANNING_JSON_SCHEMA,
                temperature=0.2,
            )
        except Exception:
            # LLM failure: no tool plan, answer conversationally.
            return ToolPlan(
                intent="conversation",
                explanation="Tool planning unavailable; answering conversationally.",
                steps=[],
            )

        try:
            parsed = json.loads(raw)
            steps = []
            for item in parsed.get("steps", []) or []:
                tool_name = item.get("tool", "")
                # Only keep steps for registered tools.
                if tool_registry.get(tool_name) is None:
                    continue
                steps.append(
                    ToolPlanStep(
                        step=int(item.get("step", len(steps) + 1)),
                        tool=tool_name,
                        description=item.get("description", ""),
                        arguments=item.get("arguments", {}) or {},
                        requires_approval=bool(item.get("requires_approval", False)),
                        depends_on=list(item.get("depends_on", []) or []),
                    )
                )
            # Sort by step number.
            steps.sort(key=lambda s: s.step)
            # Renumber sequentially.
            for i, s in enumerate(steps, start=1):
                s.step = i
                # Adjust depends_on references to new numbering.
                old_to_new = {
                    old_step: new_step
                    for new_step, old_step in enumerate(
                        [st.step for st in steps], start=1
                    )
                }
                s.depends_on = [
                    old_to_new.get(d, d) for d in s.depends_on
                ]

            return ToolPlan(
                intent=parsed.get("intent", "tool_execution"),
                explanation=parsed.get("explanation", ""),
                steps=steps,
                clarification_needed=bool(
                    parsed.get("clarification_needed", False)
                ),
                clarification_question=parsed.get("clarification_question"),
            )
        except Exception:
            # Malformed JSON: no tool plan.
            return ToolPlan(
                intent="conversation",
                explanation="Tool plan could not be parsed; answering conversationally.",
                steps=[],
            )
