# AI-Powered Lead Scoring & Routing (n8n)

**In plain terms:** This automatically checks new sales leads for missing
or incorrect information, scores them with AI, and routes them to the
right follow-up list — so nothing incomplete or duplicate reaches a rep,
and nobody has to sort leads by hand.

**Why it matters:** The same logic — validate data before it enters a
system, catch errors automatically, keep records clean and correctly
routed — applies directly to maintaining accurate CRM and file records
in any operational setting.

*(Screenshot of the workflow canvas below)*

<img width="1558" height="681" alt="image" src="https://github.com/user-attachments/assets/b3625475-f7ce-48a6-a372-a5ce59636c99" />


---

## Status: Working prototype

## What it does

- Manual trigger simulates a lead entering the CRM
- Validates required fields (company, industry, employees, job title,
  lead source) before scoring — incomplete leads never waste a scoring
  call
- AI scores the lead 0–100
- Routes automatically: Hot (>80) → Slack alert, Warm (60–80) → follow-up
  list, Cold (<60) → nurture list
- Anything malformed or incomplete falls back to a Slack alert instead of
  silently failing

## Roadmap

- [x] Core scoring/routing workflow
- [x] Field validation before scoring
- [ ] Lead deduplication
- [ ] Live lead source (replacing manual trigger)
- [ ] CRM adapter pattern

---

## Technical notes

*(For readers who want the implementation detail)*

- Part of a broader AI sales-ops architecture project.
- The routing step originally used Number-type conditions, which threw
  errors on non-numeric input. Switched to Boolean-type JS expressions
  using `Number($json.output.score)` so malformed scores fail gracefully
  into the fallback branch instead of breaking the workflow.
- Field validation happens before the AI call, not after, to avoid
  spending LLM calls on incomplete leads.
