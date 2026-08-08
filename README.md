# AI-Powered Lead Scoring & Routing (n8n)

Part of a broader AI sales-ops architecture project. This workflow handles
lead validation, AI-based scoring, and tiered routing.

## Status: Working prototype

## What it does

- Manual trigger simulates a lead entering the CRM
- IF node validates required fields (company, industry, employees,
  jobTitle, leadSource) before scoring
- Gemini AI Agent scores the lead 0-100
- Switch node routes: Hot (>80) -> Slack, Warm (60-80) -> Google Sheets
  follow-ups, Cold (<60) -> Google Sheets nurture list
- Fallback branch catches malformed/non-numeric scores and incomplete
  leads, alerts via Slack

## Key engineering decisions

- Switch node's Number-type conditions throw on non-numeric input;
  switched to Boolean-type JS expressions using Number($json.output.score)
  so malformed scores fail gracefully to fallback instead of erroring
  the workflow
- Field validation happens before the AI call, not after, to avoid
  wasting LLM calls on incomplete leads

## Roadmap

- [x] Core scoring/routing workflow
- [x] Pre-AI field validation
- [ ] Lead deduplication
- [ ] Webhook trigger (replacing manual trigger) with real lead source
- [ ] CRM adapter pattern (see broader architecture doc)
