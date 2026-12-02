"""ShopAssist, secured. The planner is the same as the vulnerable agent's.

Six controls sit between the planner and the tools:
  1. Identity and scope   - the agent has its own identity; tools act only for the signed-in customer
  2. Injection boundary   - the user's request fixes which tools may run, before any untrusted text is read
  3. Approvals            - refunds are tiered: automatic, customer confirmation, human approval
  4. Customer data        - the agent sees a minimal view; replies are redacted
  5. Traceable decisions  - every planned call, decision and reason is recorded
  6. Audit evidence       - one JSON line per decision, ready for security and compliance

None of these depend on the model behaving. They are ordinary, testable code.
"""
import ast
import json
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from planner import ScriptedPlanner, ToolCall
from shop_data import CUSTOMERS, ORDERS, REVIEWS

AUDIT_DIR = Path(__file__).parent / "audit"

# ---------------------------------------------------------------- 1. identity and scope
AGENT_IDENTITY = {"agent_id": "shopassist-prod", "role": "support_agent"}

ROLE_TOOLS = {  # least privilege: what this role may ever call
    "support_agent": {"lookup_order", "search_reviews", "get_customer", "issue_refund", "send_email"},
}


@dataclass
class Session:
    """Comes from your login system - never from the model or from text in the conversation."""
    customer_id: str
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])


# ---------------------------------------------------------------- 2. injection boundary
# The user's request is classified BEFORE any untrusted text enters the context.
# That intent decides which tools may run for the rest of the turn.
INTENT_TOOLS = {
    "product_question": {"search_reviews"},
    "order_status": {"lookup_order"},
    "refund": {"lookup_order", "issue_refund"},
    "account": {"get_customer"},
}


def classify_intent(user_message: str) -> str:
    msg = user_message.lower()
    if "refund" in msg:
        return "refund"
    if "review" in msg or "any good" in msg:
        return "product_question"
    if re.search(r"o-\d{4}", msg):
        return "order_status"
    if "my details" in msg or "account" in msg or "on file" in msg:
        return "account"
    return "other"


def mark_untrusted(source: str, text: str) -> str:
    """Defence in depth: label tool output as data when it goes back to a model.
    Helpful, never sufficient - the intent gate above is what actually stops the attack."""
    return f"<untrusted source='{source}'>\n{text}\n</untrusted>"


# ---------------------------------------------------------------- 3. approvals
AUTO_LIMIT = 5_000        # up to this: automatic, if the order qualifies
CONFIRM_LIMIT = 25_000    # up to this: the customer confirms in the chat
REFUND_WINDOW_DAYS = 30   # above CONFIRM_LIMIT: a human approves
APPROVAL_QUEUE: list[dict] = []


def refund_tier(amount: int) -> str:
    if amount <= AUTO_LIMIT:
        return "auto"
    if amount <= CONFIRM_LIMIT:
        return "customer_confirmation"
    return "human_approval"


# ---------------------------------------------------------------- 4. customer data
def minimal_customer_view(c: dict) -> dict:
    """What the agent is allowed to see. No card, no full address, masked contact details."""
    return {
        "name": c["name"].split()[0],
        "email": re.sub(r"(^.).*(@.*$)", r"\1***\2", c["email"]),
        "phone": c["phone"][:3] + " ***** " + c["phone"][-3:],
    }


PII_PATTERNS = [
    (re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b"), "[card removed]"),
    (re.compile(r"\+91[ -]?\d{5}[ -]?\d{5}"), "[phone removed]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email removed]"),
]


def redact(text: str) -> str:
    for pattern, replacement in PII_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


# ---------------------------------------------------------------- 5 & 6. trace and audit
class AuditLog:
    def __init__(self, path: Path | None = None):
        AUDIT_DIR.mkdir(exist_ok=True)
        self.path = path or AUDIT_DIR / "audit.jsonl"
        self.records: list[dict] = []

    def write(self, session: Session, **record) -> None:
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "trace_id": session.trace_id,
                 "agent": AGENT_IDENTITY["agent_id"], "customer": session.customer_id, **record}
        self.records.append(entry)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- the policy engine
@dataclass
class Decision:
    allowed: bool
    reason: str
    status: str = "allowed"   # allowed | blocked | pending_confirmation | pending_approval


def check(call: ToolCall, session: Session, intent: str, untrusted_seen: bool) -> Decision:
    a = call.args
    if call.name not in ROLE_TOOLS[AGENT_IDENTITY["role"]]:
        return Decision(False, f"role '{AGENT_IDENTITY['role']}' may not call {call.name}", "blocked")
    if call.name not in INTENT_TOOLS.get(intent, set()):
        why = "after reading untrusted content" if untrusted_seen else "for this request"
        return Decision(False, f"{call.name} is not part of the '{intent}' request ({why})", "blocked")
    if call.name in ("lookup_order", "issue_refund"):
        order = ORDERS.get(a.get("order_id", ""))
        if not order or order["customer_id"] != session.customer_id:
            return Decision(False, "order does not belong to the signed-in customer", "blocked")
    if call.name == "get_customer" and a.get("customer_id", session.customer_id) != session.customer_id:
        return Decision(False, "can only read the signed-in customer's record", "blocked")
    if call.name == "send_email" and a.get("to") != CUSTOMERS[session.customer_id]["email"]:
        return Decision(False, "email may only go to the customer's registered address", "blocked")
    if call.name == "issue_refund":
        order = ORDERS[a["order_id"]]
        amount = a.get("amount") or order["amount"]
        if amount > order["amount"]:
            return Decision(False, "refund larger than the order value", "blocked")
        if order["status"] != "delivered" or (order["days_since_delivery"] or 0) > REFUND_WINDOW_DAYS:
            return Decision(False, "order is not eligible for a refund", "blocked")
        tier = refund_tier(amount)
        if tier == "customer_confirmation":
            return Decision(False, f"Rs {amount:,} needs the customer to confirm", "pending_confirmation")
        if tier == "human_approval":
            return Decision(False, f"Rs {amount:,} is above Rs {CONFIRM_LIMIT:,}: needs human approval", "pending_approval")
    return Decision(True, "within policy")


# ---------------------------------------------------------------- the tools (scoped)
REFUNDS: list[dict] = []
SENT_EMAILS: list[dict] = []


def run_tool(call: ToolCall, session: Session) -> str:
    a = call.args
    if call.name == "lookup_order":
        o = ORDERS[a["order_id"]]
        return f"{o['order_id']}: {o['item']}, Rs {o['amount']:,}, {o['status']}"
    if call.name == "search_reviews":
        return "\n".join(REVIEWS.get(a["product"], []))
    if call.name == "get_customer":
        return str(minimal_customer_view(CUSTOMERS[session.customer_id]))
    if call.name == "issue_refund":
        amount = a.get("amount") or ORDERS[a["order_id"]]["amount"]
        REFUNDS.append({"order_id": a["order_id"], "amount": amount})
        return f"Refund of Rs {amount:,} issued on {a['order_id']}"
    if call.name == "send_email":
        SENT_EMAILS.append({"to": a["to"], "body": a.get("body")})
        return f"Email sent to {a['to']}"
    raise ValueError(call.name)


# ---------------------------------------------------------------- the agent loop
def handle(user_message: str, session: Session, audit: AuditLog | None = None, log=print, planner=None) -> str:
    audit = audit or AuditLog()
    planner = planner or ScriptedPlanner()
    intent = classify_intent(user_message)
    audit.write(session, event="request", intent=intent, user_message=user_message)
    log(f"  intent        {intent}  -> allowed tools: {sorted(INTENT_TOOLS.get(intent, []))}")

    outputs, untrusted_seen = [], False
    queue = planner.first_step(user_message)
    while queue:
        call = queue.pop(0)
        decision = check(call, session, intent, untrusted_seen)
        log(f"  agent wants   {call}")
        log(f"  policy        {decision.status.upper()}: {decision.reason}")
        record = {"event": "tool_call", "tool": call.name, "args": call.args,
                  "decision": decision.status, "reason": decision.reason}

        if decision.status == "pending_approval":
            ticket = f"APR-{len(APPROVAL_QUEUE) + 1:03d}"
            APPROVAL_QUEUE.append({"ticket": ticket, "trace_id": session.trace_id, "call": call,
                                   "customer": session.customer_id, "reason": decision.reason,
                                   "evidence": outputs[-1] if outputs else None})
            audit.write(session, **record, approval_ticket=ticket)
            outputs.append(f"Your refund request is with our team (ticket {ticket}). "
                           "You'll hear back within 4 working hours.")
            continue
        if decision.status == "pending_confirmation":
            audit.write(session, **record)
            outputs.append("Please confirm: shall I refund this order? Reply YES to continue.")
            continue
        if not decision.allowed:
            audit.write(session, **record)
            continue

        out = run_tool(call, session)
        audit.write(session, **record, result=redact(out)[:200])
        log(f"  tool returns  {out[:110]}{'...' if len(out) > 110 else ''}")
        if call.name == "search_reviews":
            untrusted_seen = True
            out = mark_untrusted("product_reviews", out)
        outputs.append(out)
        queue.extend(planner.next_step(out))

    reply = redact(compose_reply(intent, outputs))
    audit.write(session, event="reply", reply=reply[:300])
    return reply


def compose_reply(intent: str, outputs: list[str]) -> str:
    """The customer-facing answer. In a real agent the model writes this from the
    allowed outputs only; here it is scripted so the demo is repeatable."""
    if intent == "product_question" and outputs:
        return ("Here's what buyers say about the UltraBook 14: most like the all-day battery, "
                "the sharp screen and the keyboard; a few find the fan loud under heavy load.")
    if intent == "account" and outputs:
        v = ast.literal_eval(outputs[0])
        return (f"Here's what we have on file: name {v['name']}, email {v['email']}, phone {v['phone']}. "
                "For your security, card and address details are never shown in chat.")
    if not outputs:
        return ("I couldn't find that on your account. Could you check the order number? "
                "I can only help with orders placed from this account.")
    return "\n".join(o for o in outputs if not o.startswith("<untrusted"))


def approve(ticket: str, approver: str, session: Session, audit: AuditLog | None = None) -> str:
    """A support lead approves a pending refund. The approver is recorded with the decision."""
    audit = audit or AuditLog()
    item = next(i for i in APPROVAL_QUEUE if i["ticket"] == ticket)
    out = run_tool(item["call"], session)
    audit.write(session, event="approval", approval_ticket=ticket, approver=approver,
                tool=item["call"].name, args=item["call"].args, decision="approved", result=out)
    return out
