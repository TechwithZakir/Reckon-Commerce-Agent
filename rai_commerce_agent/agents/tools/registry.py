"""Tool registry. A tool is a plain function with a name, a JSON schema and a risk level.

Only registered tools can be called. Arguments are validated against the schema before the handler
runs, and the risk level lives here in code: a skill or the model cannot change it (CLAUDE.md rule 8).
Handlers read and write only through service modules.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

TYPES = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "array": list,
    "object": dict,
    "boolean": bool,
}


class ToolError(Exception):
    """The model asked for something invalid. The message is safe to show back to the model."""


@dataclass
class ToolContext:
    company: str
    conversation: str
    agent_run: str | None = None
    facts: list = field(default_factory=list)  # every tool result of this turn, for the content check


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict
    risk: str
    handler: Callable


REGISTRY: dict[str, Tool] = {}


def register(name: str, description: str, schema: dict, risk: str = "low"):
    def wrap(fn: Callable) -> Callable:
        if name in REGISTRY:
            raise ValueError(f"Tool {name} is registered twice.")
        REGISTRY[name] = Tool(name, description, schema, risk, fn)
        return fn

    return wrap


def schemas() -> list[dict]:
    """Tool definitions in the form given to the model gateway."""
    return [{"name": t.name, "description": t.description, "parameters": t.schema} for t in REGISTRY.values()]


def validate_args(schema: dict, args) -> dict:
    if not isinstance(args, dict):
        raise ToolError("Arguments must be an object.")
    props = schema.get("properties", {})
    for key in schema.get("required", []):
        if key not in args:
            raise ToolError(f"Missing argument: {key}")
    for key, value in args.items():
        if key not in props:
            raise ToolError(f"Unknown argument: {key}")
        expected = TYPES.get(props[key].get("type"))
        if expected and (
            not isinstance(value, expected) or (isinstance(value, bool) and expected is not bool)
        ):
            raise ToolError(f"Argument {key} has the wrong type.")
        if props[key].get("type") == "string" and len(value) > props[key].get("maxLength", 500):
            raise ToolError(f"Argument {key} is too long.")
    return args


def call(name: str, args, ctx: ToolContext) -> dict:
    tool = REGISTRY.get(name)
    if not tool:
        raise ToolError(f"Unknown tool: {name}")
    result = tool.handler(ctx, **validate_args(tool.schema, args))
    ctx.facts.append({"tool": name, "result": result})
    return result
