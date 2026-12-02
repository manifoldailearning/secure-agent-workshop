# Secure Your AI Agent — workshop code

ShopAssist is an e-commerce support agent. It can look up orders, read product reviews,
read the customer's record, issue refunds and send email. This folder has two versions:

| File | What it is |
|---|---|
| `vulnerable_agent.py` | The way most demos build it: one admin credential, every tool, no checks |
| `secure_agent.py` | The same planner with six controls between it and the tools |
| `planner.py` | A scripted stand-in for the model. It behaves like a fooled model: instructions it finds in tool output become tool calls |
| `langgraph_agent.py` | The same controls on LangGraph, with Gemini proposing the tool calls. Used by `--live` |
| `shop_data.py` | Two customers, four orders, three product reviews — one of them an attack |
| `demo.py` | The five demos. Add `--live` to run them through LangGraph and Gemini |
| `tests/test_attacks.py` | Attack replay tests for CI. No network |
| `tests/test_live_gemini.py` | The same session against Gemini. Not part of `pytest -q` |
| `THREAT_CHECKLIST.md` | The checklist to run against your own agent |
| `CODE_WALKTHROUGH.md` | How the code and demos work, and what to point at |

## Setup

Python 3.10 or newer. One virtualenv covers the offline demos, the tests, and the live model.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

For the live demos, put a Google AI Studio key in `.env` in this folder. That file stays local.

```bash
echo 'GEMINI_API_KEY=your-key-here' > .env
```

The live model defaults to `gemini-3.1-flash-lite`, which follows the note hidden in the review. Set `GEMINI_MODEL` in `.env` to use a different AI Studio model.

## Run the offline demos

No API key and no network. Every run is identical.

```bash
.venv/bin/python demo.py scope     # Part 1 — identity and scope
.venv/bin/python demo.py inject    # Part 2 — a product review that refunds Rs 54,999
.venv/bin/python demo.py approve   # Part 3 — three refunds, three approval tiers
.venv/bin/python demo.py data      # Part 4 — what the agent sees and what it may say
.venv/bin/python demo.py audit     # Part 5 — the decision trace and the evidence pack
.venv/bin/python demo.py all

.venv/bin/python -m pytest -q      # 7 passed
```

## Run the same demos on Gemini

`--live` keeps the five demos and swaps the scripted planner for LangGraph. Gemini proposes every tool call. `check()` in the graph's gateway is what allows or blocks it. The vulnerable demo uses the same model with that gateway removed.

```bash
.venv/bin/python demo.py scope --live
.venv/bin/python demo.py inject --live
.venv/bin/python demo.py approve --live
.venv/bin/python demo.py data --live
.venv/bin/python demo.py audit --live
.venv/bin/python demo.py all --live

.venv/bin/python tests/test_live_gemini.py
```

`pytest -q` does not call Gemini. Pass the live file when you want that session:

```bash
.venv/bin/python -m pytest tests/test_live_gemini.py -q
```

## The six controls

1. **Identity and scope** — the agent runs as its own identity with a fixed role; the customer comes from the login session, never from the conversation; every tool checks ownership.
2. **Injection boundary** — the user's request is classified *before* any untrusted text is read, and that intent fixes which tools may run. Text from reviews, tickets, emails and documents can't add tools.
3. **Approvals** — refunds are tiered: automatic up to Rs 5,000, customer confirmation up to Rs 25,000, human approval above. The approver sees the evidence and is recorded.
4. **Customer data** — the agent sees a minimal, masked view; replies are redacted; email goes only to the registered address.
5. **Traceable decisions** — every proposed tool call, the policy decision and the reason are recorded under one trace id.
6. **Audit evidence** — `audit/audit.jsonl` holds one JSON line per decision: what security, compliance and your manager need to sign off.

Why a scripted planner for the rehearsal? So every run is identical in front of an audience. The live path is there to show a real model propose the same calls. The controls do not depend on the model behaving — that is the point.

Systems ship. Demos don't. — Nachiketh Murthy, Manifold AI Learning
