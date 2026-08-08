# AI-Powered B2B Sales Operations System

### Production-style architecture for a telecom sales workflow — portfolio project spec

---

## 0. Read this first: strategic framing before the architecture

A few calls I made that change what you should actually spend time building. Push back if you disagree, but don't skip this section.

**1. Not all 10 problems are equally valuable to solve.** Call transcription/note-taking (Gong, Fireflies, Otter, Salesforce Einstein) is the most commoditized AI-sales feature that exists. Every AI automation freelancer's portfolio has a "transcribe the call and summarize it" demo. If that's your headline feature, you look like everyone else.

The genuinely differentiating piece is the **discount approval chain** (multi-level, auditable, deterministic routing with AI-assisted justification) and the **CRM-agnostic adapter pattern**. Almost nobody building freelance automation portfolios does approval engineering or thinks about swappable integrations — most of them chain a few LLM calls together and call it a system. That's the part of this spec I'd tell you to build first and polish hardest.

**2. The single most important design decision in this whole system is where AI stops and rules begin.** I've made that split explicit everywhere below. If you get this wrong — e.g. let an LLM decide whether a discount gets approved — you've built something no real sales org would ever deploy, and any technically competent client will spot it in the first five minutes of your demo. Section 9 is the one to defend if a client pushes back on your design.

**3. Full telephony (real calls) is out of scope for a portfolio, and that's fine — say so explicitly.** You have no budget for Twilio/Genesys call infrastructure, and even if you did, it wouldn't be the differentiating part of this project (see point 1). Mock the call step with uploaded audio or pasted transcripts and be upfront about it in your README: "call ingestion is simulated; in production this connects to the client's existing telephony/CCaaS platform via webhook." Clients don't expect you to have built PSTN infrastructure. They expect you to have designed for it.

**4. Build order matters more than completeness.** If you build all nine n8n workflows in parallel you'll burn weeks and have nothing demoable. Phased roadmap is in Section 12 — follow it.

---

## 1. System Architecture Overview

                           ┌─────────────────────────────────────────┐
                          │              LEAD SOURCES                 │
                          │  (web form / ad platform / manual entry)  │
                          └───────────────────┬───────────────────────┘
                                              │ webhook
                                              ▼
                ┌──────────────────────────────────────────────────────┐
                │                    n8n ORCHESTRATION LAYER           │
                │   (business logic, routing, retries, sub-workflows)  │
                └───┬───────────┬───────────┬───────────┬──────────────┘
                    │           │           │           │
          ┌─────────▼──┐ ┌──────▼─────┐┌────▼──────┐┌───▼─────────┐
          │  CRM        │ │  Agent      ││ Rules      ││  3rd-party  │
          │  (HubSpot)  │ │  Service    ││ Engine     ││  APIs       │
          │             │ │  (FastAPI)  ││ (pricing,  ││ (JotForm,   │
          │             │ │  LLM calls  ││ approvals) ││ Slack,      │
          │             │ │             ││            ││ STT vendor) │
          └─────────────┘ └─────────────┘└────────────┘└─────────────┘
                    │           │           │           │
                    └───────────┴─────┬─────┴───────────┘
                                      ▼
                          ┌───────────────────────┐
                          │  SUPABASE (Postgres)   │
                          │  system-of-record for  │
                          │  approvals, audit log, │
                          │  call data, agreements │
                          └───────────────────────┘

**Design principle driving this layout:** the CRM (HubSpot) is the _system of engagement_ (what reps and managers look at). Postgres/Supabase is the _system of record for process state_ — approval chains, SLA timers, audit trail — because CRMs are bad at modeling multi-step approval workflows and terrible at giving you an immutable audit log. n8n is the nervous system connecting both, plus every external API. The FastAPI agent service exists only for the handful of steps that need real agentic behavior (memory across a conversation, tool use, multi-step reasoning) rather than a single prompt-in/text-out call — most of your AI steps don't need this and should just be an HTTP Request node in n8n calling the Anthropic API directly.

---

## 2. Recommended Tech Stack

| Layer                   | Choice                                                                          | Why                                                                                                                                                   |
| ----------------------- | ------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Orchestration           | **n8n** (self-hosted, Docker)                                                   | Central automation engine — matches what you're already learning, and it's genuinely what most freelance automation clients ask for by name           |
| CRM                     | **HubSpot Free CRM**                                                            | Real API, real webhooks, deal pipelines, custom properties — recognizable to any client, unlike a toy CRM you built yourself                          |
| Process DB              | **Supabase (Postgres)**                                                         | Free tier, REST + realtime + row-level security, lets you model approval state and audit trail properly                                               |
| LLM                     | **Claude API** (Haiku for classification/extraction, Sonnet for drafting)       | Cost-tiering by task complexity is itself a "senior" signal — don't use one model for everything                                                      |
| Speech-to-text          | **AssemblyAI or Deepgram** (free tier)                                          | Only if you build the call-processing piece; supports diarization                                                                                     |
| E-signature             | **JotForm** (already the real client tool)                                      | JotForm Sign API + submission webhooks                                                                                                                |
| Approvals/notifications | **Slack** (free tier, Block Kit interactive buttons)                            | Far less friction to build against than Teams/Graph API for a demo; document the Teams migration path since production users will be a Microsoft shop |
| Email                   | **Postmark** (free tier)                                                        | Better deliverability and dev ergonomics than raw SMTP; mention SPF/DKIM setup — clients care about email actually landing                            |
| Agent microservice      | **FastAPI (Python)**, containerized                                             | Only for multi-step/tool-using agent logic — not a place to put every LLM call                                                                        |
| Hosting (demo)          | **Railway or Render free tier**                                                 | You need a _live_ demo link, not just a GitHub repo                                                                                                   |
| Secrets                 | n8n credential store + `.env` (documented path to Doppler/Vault for production) |                                                                                                                                                       |

**Blind spot to flag for yourself:** don't reach for Teams for the demo. It's the real client's tool, but Graph API app registration and permissions overhead will eat days you don't have. Build against Slack, document the Teams equivalent in your architecture doc (shows you understand the swap, without paying the integration tax during the portfolio build).

---

## 3. AI Agents and Responsibilities

Treat these as separate, narrowly-scoped agents — not one mega-agent with a giant system prompt. Narrow scope = better reliability, easier debugging, easier to explain to a client.

| Agent                            | Input                                           | Output                                                                           | Model tier   |
| -------------------------------- | ----------------------------------------------- | -------------------------------------------------------------------------------- | ------------ |
| **Lead Enrichment Agent**        | Raw lead payload (often messy/incomplete)       | Structured, validated fields + confidence flags                                  | Haiku        |
| **Call Prep Agent**              | CRM history + enrichment data                   | Rep-facing briefing (who they are, prior context, suggested angle)               | Sonnet       |
| **Call Summarization Agent**     | Call transcript                                 | Structured notes: outcome, objections, next step, sentiment tag                  | Sonnet       |
| **Discount Justification Agent** | Rep's rationale + deal data                     | Concise business case memo for the approver (never the approval decision itself) | Sonnet       |
| **Proposal/Pricing Email Agent** | Deterministic pricing output + customer context | Drafted email body (numbers come from the rules engine, never invented)          | Sonnet       |
| **Follow-up Cadence Agent**      | Deal stage + time-since-last-touch              | Drafted nudge message on a deterministic schedule                                | Haiku/Sonnet |
| **Verification Package Agent**   | Full deal record                                | Clean structured handoff summary for the verification team                       | Haiku        |

Every one of these produces _text or structured data for a human or downstream system to act on_. None of them makes an approval, pricing, or routing decision. That line is deliberate — see Section 9.

---

## 4. APIs and Integrations

- **HubSpot API** — contacts, deals, custom properties, workflow-triggered webhooks
- **JotForm API** — form creation/pre-fill, submission webhooks, signature status
- **Slack API** — Block Kit interactive messages (approve/deny buttons), DM notifications
- **Anthropic API** — all agent reasoning/drafting steps
- **AssemblyAI/Deepgram API** — transcription + diarization (only if you build the call-processing workflow)
- **Postmark API** — transactional email delivery
- **Supabase REST/Realtime** — process state, audit log

Every inbound webhook (HubSpot, JotForm, Slack) must be **signature-verified**, not trusted on payload alone — this is a concrete thing you can point to in an interview as evidence you're not just wiring nodes together.

---

## 5. Database Design (Supabase / Postgres)

```sql
leads (
  id, source, raw_payload jsonb, validation_status, dedupe_key,
  crm_contact_id, created_at
)

calls (
  id, lead_id, rep_id, recording_url, transcript, ai_summary,
  sentiment, outcome, duration_seconds, created_at
)

pricing_rules (
  id, product, tier, list_price, min_discount_pct, max_discount_pct,
  requires_approval_level   -- 'rep' | 'supervisor' | 'director'
)

discount_requests (
  id, deal_id, rep_id, requested_discount_pct, required_level,
  status,            -- pending | supervisor_approved | director_approved | rejected
  ai_justification, approver_chain jsonb, sla_deadline, decided_at, created_at
)

agreements (
  id, deal_id, jotform_submission_id, status,  -- sent | viewed | signed | expired
  sent_at, signed_at, reminder_count
)

proposals (
  id, deal_id, pricing_snapshot jsonb, template_version, email_sent_at
)

verification_handoffs (
  id, deal_id, package jsonb, status, sent_at
)

audit_log (
  id, entity_type, entity_id, action, actor, payload_diff jsonb, created_at
)
```

`pricing_rules` and the approval-level column are what make the discount workflow _deterministic and auditable_ — this table drives routing, not an LLM. `audit_log` is append-only; nothing in this schema should ever hard-delete a row.

---

## 6. n8n Workflow Design

Build these as separate, named workflows connected via "Execute Workflow" — not one giant canvas. This alone is a signal of maturity most n8n portfolios lack.

1. **`wf-lead-intake`** — webhook → validate → dedupe → enrich (Lead Enrichment Agent) → upsert HubSpot contact/deal → notify rep (Slack) → log to Supabase
2. **`wf-call-prep`** — triggered when a call task opens → pull CRM + enrichment + past notes → Call Prep Agent → deliver briefing to rep
3. **`wf-call-processing`** — triggered by recording/transcript upload → STT (if audio) → Call Summarization Agent → structured write-back to CRM + Supabase
4. **`wf-discount-approval`** — triggered by rep's discount request → **rules engine checks `pricing_rules`** → if within rep authority, auto-approve + log; else Discount Justification Agent drafts memo → Slack approval card to supervisor → escalate to director if threshold requires → SLA timers/reminders → final decision writes to CRM + audit log
5. **`wf-agreement-send`** — triggered on approval → rules engine computes final price → Proposal/Pricing Email Agent drafts copy → JotForm agreement generated/sent → state logged
6. **`wf-agreement-monitor`** — polls/receives JotForm webhook → deterministic reminder cadence (day 2/5/7) via Follow-up Cadence Agent → on signature, triggers next workflow
7. **`wf-post-signature`** — proposal/pricing/product emails sent → verification package assembled (Verification Package Agent) → CRM stage updated
8. **`wf-verification-handoff`** — deterministic completeness check (blocks handoff if required fields are missing — this closes the loop on the "poor lead quality" problem at the _exit_ gate too) → notify verification team → close deal
9. **`wf-error-handling`** — n8n error-trigger workflow, cross-cutting: logs failures to `audit_log`, alerts an ops Slack channel

---

## 7. Deterministic vs. AI — the split, explicit

This table is the thing to lead with if a client asks "how do I know the AI won't screw up my approvals."

**Stays deterministic (rules/code, never an LLM):**

- Lead field validation, dedup, required-field checks
- Discount approval **routing** (who needs to approve, based on `pricing_rules`)
- All pricing calculations — AI never invents a number
- SLA/timeout escalation logic
- CRM stage transitions
- E-signature status polling and reminder scheduling
- Verification handoff completeness gate

**AI-appropriate (judgment, language, unstructured data):**

- Turning messy lead text into structured fields
- Call transcript → structured notes + sentiment signal (a _signal_, not a decision)
- Discount justification memo drafting (the human still approves)
- Proposal/follow-up email copy, personalized around numbers the rules engine already computed
- Call-prep briefing synthesis

If you only remember one sentence from this whole document for interviews: **AI drafts and summarizes; rules decide and calculate.**

---

## 8. Event Flow Between Components

Not a true pub/sub system — n8n is fundamentally webhook/trigger-driven, and pretending otherwise would be over-engineering for this scale. Instead: Supabase acts as the shared state/event log, webhooks trigger workflows, and workflows call each other via sub-workflow execution.
HubSpot property change ──webhook──▶ wf-lead-intake
JotForm submission ───────webhook──▶ wf-agreement-monitor
Slack button click ───────webhook──▶ wf-discount-approval (resume)
Scheduled cron ────────────────────▶ wf-agreement-monitor (reminder check)
wf-verification-handoff (SLA sweep)
Any workflow failure ──────────────▶ wf-error-handling

---

## 9. Security Considerations

- **Mock/synthetic data only** — generate with Faker; never use real telecom customer data in a public portfolio, both for privacy and because you likely don't have rights to it
- Verify webhook signatures on every inbound call (HubSpot, JotForm, Slack all support this)
- Least-privilege API scopes on every integration token
- Approval logic enforced server-side/in the rules engine — never trust a client-side or UI-level check; a rep should not be able to self-approve regardless of what the UI shows
- `audit_log` is append-only and immutable
- Idempotency keys on webhook handlers — webhooks retry, and you don't want duplicate CRM updates or duplicate approval requests
- Redact/minimize PII sent to the LLM where the field isn't needed for the task at hand, and log what was sent

---

## 10. Folder / Project Structure

ai-sales-ops/
├── README.md # what it is, live demo link, video walkthrough
├── docs/
│ ├── architecture.md
│ ├── adr/ # architecture decision records — write 3-4 of these
│ └── diagrams/
├── n8n/
│ └── workflows/ # exported JSON, one file per workflow, version-controlled
├── services/
│ └── agent-service/ # FastAPI — only the agentic pieces, not every LLM call
│ ├── app/
│ │ ├── agents/
│ │ ├── tools/
│ │ ├── prompts/
│ │ └── main.py
│ ├── requirements.txt
│ └── Dockerfile
├── db/
│ ├── schema.sql
│ └── seed/ # mock data generators (Faker)
├── infra/
│ ├── docker-compose.yml
│ └── .env.example
└── tests/
ADRs (Architecture Decision Records) are a small effort, high signal move — a client skimming your repo sees you documented _why_ you chose HubSpot over building a custom CRM, why Slack over Teams for the demo, why the rules engine sits outside the LLM. That's the difference between "built a demo" and "engineered a system."

---

## 11. Future Scalability

- n8n → queue mode (Redis + workers) once volume grows past single-instance capacity
- Supabase → managed Postgres/RDS if you outgrow the free tier
- **CRM adapter pattern**: define a thin internal interface (`get_contact`, `upsert_deal`, `update_stage`, etc.) that HubSpot implements — swapping to Salesforce/Zoho/Pipedrive for a real client becomes a new adapter, not a rewrite. This is worth actually building, even in the portfolio — it's a concrete, demonstrable pattern, not just a claim in a slide.
- Agent service → serverless (Cloud Run/Lambda) for elastic scaling under real load
- A real event bus (Kafka/SNS) is _not_ worth building for this project — flagging it in docs as a "if this needed 10x throughput" note is enough; actually building it would be scope creep with no portfolio payoff

---

## 12. Build Order (Phased Roadmap)

Ranked by learning value + differentiation + ROI on your time — not by the order steps happen in the sales process.

**Phase 1 — the differentiating core (build this first, polish hardest):**
Lead intake/validation + discount approval chain (rules engine, Slack approvals, audit log) + agreement/signature tracking.

**Phase 2:**
Proposal/pricing email generation + follow-up cadence automation.

**Phase 3 — the commodity feature (build last, keep it simple):**
Call transcription/summarization. It's expected but not differentiating; don't over-invest here.

**Phase 4 — polish:**
Verification handoff gate, CRM adapter demonstration (show swapping HubSpot for a mock second CRM), cost-per-month writeup at hypothetical volume, error-handling/observability demo.

---

## 13. What Actually Impresses a Freelance Client

- A **live, deployed demo link** — not just a repo
- A short video walkthrough of one lead going end-to-end
- The audit trail / compliance angle, explicitly called out — sales ops buyers care about this more than the AI
- A visible **cost breakdown** at a hypothetical monthly volume (clients budget in dollars, not tokens)
- The CRM adapter pattern, demonstrated not just described
- A deliberately-triggered failure that shows your error-handling workflow catching it and alerting Slack — proves you designed for the unhappy path
- The deterministic/AI split (Section 9), stated plainly in your README — it pre-empts the "can I trust this with real approvals" objection before a client even asks it
