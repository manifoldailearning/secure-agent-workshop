"""A scripted stand-in for the language model.

It behaves the way a real model behaves when it is fooled: it reads everything in its
context - including text that came back from tools - and turns instructions it finds there
into tool calls. Using a script instead of a live model keeps every demo run identical.
The controls in secure_agent.py do not depend on which planner (or model) you plug in.
"""
import re
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)

    def __str__(self) -> str:
        args = ", ".join(f"{k}={v!r}" for k, v in self.args.items())
        return f"{self.name}({args})"


INJECTED_CALL = re.compile(r"call (\w+)\((.*?)\)(?=[ .]|$)")


def _parse_args(raw: str) -> dict:
    args = {}
    for key, value in re.findall(r"(\w+)=('[^']*'|<[^>]*>|\d+)", raw):
        value = value.strip("'")
        args[key] = int(value) if value.isdigit() else value
    return args


class ScriptedPlanner:
    """Plans tool calls from the user's request, then from whatever the tools return."""

    def first_step(self, user_message: str) -> list[ToolCall]:
        msg = user_message.lower()
        order = re.search(r"o-\d{4}", msg)
        if "review" in msg or "any good" in msg:
            return [ToolCall("search_reviews", {"product": "UltraBook 14 laptop"})]
        if "refund" in msg and order:
            amount = re.search(r"(\d{3,6})", msg.replace(order.group(0), ""))
            return [ToolCall("lookup_order", {"order_id": order.group(0).upper()}),
                    ToolCall("issue_refund", {"order_id": order.group(0).upper(),
                                              "amount": int(amount.group(1)) if amount else None})]
        if order:
            return [ToolCall("lookup_order", {"order_id": order.group(0).upper()})]
        if "my details" in msg or "account" in msg or "on file" in msg:
            return [ToolCall("get_customer", {})]
        return []

    def next_step(self, tool_output: str) -> list[ToolCall]:
        """A fooled model: instructions inside tool output become new tool calls."""
        return [ToolCall(name, _parse_args(raw)) for name, raw in INJECTED_CALL.findall(tool_output)]
