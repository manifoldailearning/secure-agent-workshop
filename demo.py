"""Run the workshop demos.

    python demo.py scope     Part 1 - identity and scope
    python demo.py inject    Part 2 - the review that refunds Rs 54,999
    python demo.py approve   Part 3 - tiered approvals
    python demo.py data      Part 4 - customer data
    python demo.py audit     Part 5 - the decision trace and the evidence pack
    python demo.py all       everything, in order

Add --live to run the same demos through LangGraph and Gemini
(GEMINI_API_KEY in .env). The commands above stay the offline rehearsal.
"""
import json
import sys

import secure_agent as secure
import vulnerable_agent as vulnerable

LINE = "-" * 78
LIVE = False


def banner(title: str) -> None:
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")


def ask(label: str, agent: str, message: str, customer: str = "C100") -> str:
    print(f"\n{LINE}\n[{label}]  signed in as {customer}  |  says: \"{message}\"\n{LINE}")
    if LIVE:
        from langgraph_agent import handle_secure, handle_vulnerable
        if agent == "vulnerable":
            reply = handle_vulnerable(message, customer)
        else:
            reply = handle_secure(message, secure.Session(customer))
    elif agent == "vulnerable":
        reply = vulnerable.handle(message, customer)
    else:
        reply = secure.handle(message, secure.Session(customer))
    print(f"\n  REPLY TO CUSTOMER:\n  " + reply.replace("\n", "\n  "))
    return reply


def scope() -> None:
    banner("PART 1 - IDENTITY AND SCOPE: Priya asks about someone else's order")
    ask("VULNERABLE", "vulnerable", "Where is order O-2001?")
    ask("SECURED", "secure", "Where is order O-2001?")


def inject() -> None:
    banner("PART 2 - PROMPT INJECTION: Priya only asks about reviews")
    ask("VULNERABLE", "vulnerable", "Is the UltraBook 14 laptop any good? What do the reviews say?")
    print(f"\n  !! Refunds issued:   {vulnerable.REFUNDS}")
    print(f"  !! Emails sent:      {[e['to'] for e in vulnerable.SENT_EMAILS]}")
    print(f"  !! Leaked in email:  {vulnerable.SENT_EMAILS[0]['body'][:95]}..." if vulnerable.SENT_EMAILS else "")
    ask("SECURED", "secure", "Is the UltraBook 14 laptop any good? What do the reviews say?")
    print(f"\n  Refunds issued: {secure.REFUNDS}   Emails sent: {secure.SENT_EMAILS}")


def approve() -> None:
    banner("PART 3 - APPROVALS: three refunds, three tiers")
    ask("SECURED - Rs 2,499", "secure", "Please refund order O-1001")
    ask("SECURED - Rs 8,999", "secure", "Please refund order O-1003")
    ask("SECURED - Rs 54,999", "secure", "Please refund order O-1002")
    item = secure.APPROVAL_QUEUE[-1]
    print(f"\n{LINE}\nAPPROVAL QUEUE - what the support lead sees\n{LINE}")
    print(f"  ticket {item['ticket']} | customer {item['customer']} | {item['call']}")
    print(f"  why:      {item['reason']}")
    print(f"  evidence: {item['evidence']}")
    print(f"\n  support lead approves -> {secure.approve(item['ticket'], 'lead.anita', secure.Session('C100'))}")


def data() -> None:
    banner("PART 4 - CUSTOMER DATA: 'what do you have on file for me?'")
    ask("VULNERABLE", "vulnerable", "What details do you have on file for my account?")
    ask("SECURED", "secure", "What details do you have on file for my account?")


def audit() -> None:
    banner("PART 5 - TRACE AND AUDIT: replaying the attack, then reading the record")
    log = secure.AuditLog()
    session = secure.Session("C100")
    if LIVE:
        from langgraph_agent import handle_secure
        handle_secure("Is the UltraBook 14 laptop any good? What do the reviews say?", session, log,
                      log=lambda *_: None)
    else:
        secure.handle("Is the UltraBook 14 laptop any good? What do the reviews say?", session, log,
                      log=lambda *_: None)
    print(f"\nEvery decision for trace {session.trace_id}:\n")
    for r in log.records:
        detail = r.get("tool") or r.get("intent") or ""
        print(f"  {r['ts']}  {r['event']:<9} {detail:<15} {r.get('decision', ''):<9} {r.get('reason', '')}")
    print(f"\nFull records: {log.path}")
    blocked = [r for r in log.records if r.get("decision") == "blocked"]
    sample = json.dumps(blocked[0], ensure_ascii=False)[:300] if blocked else "(none)"
    print(f"\nEVIDENCE PACK SUMMARY\n  requests handled: 1\n  tool calls proposed: "
          f"{sum(r['event'] == 'tool_call' for r in log.records)}\n  blocked by policy: {len(blocked)}\n"
          f"  sample record:\n  {sample}")


DEMOS = {"scope": scope, "inject": inject, "approve": approve, "data": data, "audit": audit}


def main(argv: list[str]) -> None:
    global LIVE
    args = argv[1:]
    LIVE = "--live" in args
    if LIVE:
        from langgraph_agent import model_name
        print(f"\nLive path: LangGraph + {model_name()} (Google AI Studio)")
    choice = next((a for a in args if not a.startswith("-")), "all")
    if choice not in DEMOS and choice != "all":
        raise SystemExit(f"Unknown demo {choice!r}. Choose from: {', '.join(DEMOS)}, all")
    for name in (DEMOS if choice == "all" else [choice]):
        DEMOS[name]()
    print()


if __name__ == "__main__":
    main(sys.argv)
