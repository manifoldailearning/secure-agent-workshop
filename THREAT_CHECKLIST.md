# AI agent threat checklist

Run this against any agent before it touches real customers, money or data.
Every "no" is a finding.

## 1. Identity and scope
- [ ] The agent has its own identity (service account), not a person's or an admin key
- [ ] Each tool is granted to the agent's role explicitly; nothing is allowed by default
- [ ] The acting user comes from your login session, never from text in the conversation
- [ ] Every tool checks ownership (this order, this account, this tenant) on the server side
- [ ] Credentials are short-lived and scoped per tool where the platform allows it

## 2. Prompt-injection boundary
- [ ] You have listed every place untrusted text enters: user input, reviews, tickets, emails, web pages, retrieved documents, tool and API output
- [ ] The tools allowed for a request are decided before untrusted text is read
- [ ] Untrusted text can never add a tool, change a recipient, or change an amount
- [ ] Outbound actions (email, webhooks, links in replies) go only to allowlisted destinations
- [ ] Untrusted content is labelled as data when passed to the model — as defence in depth, not as the fix
- [ ] You have tested with injected instructions in every untrusted source

## 3. Approvals for sensitive actions
- [ ] Every action is classified: automatic, user confirmation, human approval, or never
- [ ] Thresholds are in code or configuration, not in the prompt
- [ ] The approver sees the request, the evidence and the reason it needs approval
- [ ] Approvals expire, and the approver's identity is recorded
- [ ] Irreversible actions (payments, deletions, external messages) never run on model output alone

## 4. Customer data
- [ ] The agent receives the minimum fields it needs; card numbers and full addresses are never in its context
- [ ] Replies are filtered for personal data before they leave the system
- [ ] Logs and traces store redacted values
- [ ] Data never leaves for a destination the customer did not choose
- [ ] Retention of conversations and traces is defined and enforced

## 5. Traceable, testable decisions
- [ ] Every request has a trace id linking intent, proposed calls, decisions, results and the reply
- [ ] Every blocked call is recorded with its reason
- [ ] Known attacks are replayed as automated tests on every change to prompts, tools, models or policy
- [ ] A failed security test blocks the release

## 6. Audit evidence
- [ ] You can answer, for any action: who asked, what the agent proposed, what policy decided, who approved, what happened
- [ ] Audit records are append-only and kept for the period your compliance team requires
- [ ] You can produce a summary for a review: requests, actions, blocks, approvals, incidents
