"""IQHome 0.x switches nothing. This is a promise, so a test keeps it."""

from __future__ import annotations

import ast
from pathlib import Path

SOURCE = Path(__file__).parent.parent / "custom_components" / "iqhome"
FORBIDDEN = {
    "async_call",
    "async_set",
    "async_set_internal",
    "async_toggle",
    "async_turn_off",
    "async_turn_on",
    "async_fire",
    "async_fire_internal",
    "async_call_action_from_config",
    "fire",
    "turn_off",
    "turn_on",
}


def test_no_code_that_could_switch_something():
    for path in SOURCE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            name = getattr(node, "attr", None) or getattr(node, "id", None)
            assert name not in FORBIDDEN, f"{path.name}:{node.lineno} benutzt {name}"
            if isinstance(node, ast.Attribute) and node.attr == "call":
                raise AssertionError(f"{path.name}:{node.lineno} ruft einen Dienst auf")


def test_the_page_calls_no_service_either():
    for path in (SOURCE / "frontend").glob("*.js"):
        text = path.read_text(encoding="utf-8")
        for word in ("callService", "call_service", "callApi", "fire_event"):
            assert word not in text, f"{path.name} benutzt {word}"
