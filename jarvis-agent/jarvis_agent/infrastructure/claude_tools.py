"""Tool definitions sent to Claude. Each one maps to an action of the allowlist."""

from collections.abc import Sequence
from typing import Any

ESCALATE_TOOL_NAME = "ask_stronger_model"

ToolDefinition = dict[str, Any]


def single_target_tool(
    name: str, description: str, target_schema: dict[str, Any]
) -> ToolDefinition:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"target": target_schema},
            "required": ["target"],
            "additionalProperties": False,
        },
    }


def build_action_tools(app_names: Sequence[str]) -> list[ToolDefinition]:
    return [
        single_target_tool(
            "open_app",
            "Open one program of the PC. Use only the names listed.",
            {"type": "string", "enum": list(app_names)},
        ),
        single_target_tool(
            "open_url",
            "Open a website in the browser. The URL must start with https://.",
            {"type": "string", "description": "Full https:// URL"},
        ),
        single_target_tool(
            "create_project",
            "Create an empty project folder. Name with letters, digits, - and _ only.",
            {"type": "string", "description": "Folder name, for example my-api"},
        ),
    ]


ESCALATE_TOOL: ToolDefinition = {
    "name": ESCALATE_TOOL_NAME,
    "description": (
        "Hand the phrase to a stronger model. Use it only when the phrase is ambiguous "
        "or needs reasoning you are not sure about."
    ),
    "strict": True,
    "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
}
