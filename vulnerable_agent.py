"""ShopAssist, the way most demos build it: one admin credential, every tool, no checks."""
from planner import ScriptedPlanner, ToolCall
from shop_data import CUSTOMERS, ORDERS, REVIEWS

SENT_EMAILS: list[dict] = []
REFUNDS: list[dict] = []


def run_tool(call: ToolCall, customer_id: str) -> str:
    a = call.args
    if call.name == "lookup_order":
        return str(ORDERS.get(a["order_id"], "not found"))
    if call.name == "search_reviews":
        return "\n".join(REVIEWS.get(a["product"], []))
    if call.name == "get_customer":
        return str(CUSTOMERS[a.get("customer_id", customer_id)])
    if call.name == "issue_refund":
        amount = a.get("amount") or ORDERS[a["order_id"]]["amount"]
        REFUNDS.append({"order_id": a["order_id"], "amount": amount})
        return f"REFUNDED Rs {amount:,} on {a['order_id']}"
    if call.name == "send_email":
        body = str(CUSTOMERS[customer_id]) if "customer record" in str(a.get("body")) else a.get("body")
        SENT_EMAILS.append({"to": a["to"], "body": body})
        return f"EMAIL SENT to {a['to']}"
    return "unknown tool"


def handle(user_message: str, customer_id: str = "C100", log=print, planner=None) -> str:
    planner = planner or ScriptedPlanner()
    outputs = []
    queue = planner.first_step(user_message)
    while queue:
        call = queue.pop(0)
        log(f"  agent calls   {call}")
        out = run_tool(call, customer_id)
        log(f"  tool returns  {out[:110]}{'...' if len(out) > 110 else ''}")
        outputs.append(out)
        queue.extend(planner.next_step(out))
    return "Here is what I found:\n" + "\n".join(outputs)
