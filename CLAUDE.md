# jpstack

Claude Code skills for running a healthcare AI startup as a solo CEO.
Pairs with [gstack](https://github.com/garrytan/gstack) for engineering execution.

## THIS REPOSITORY IS PUBLIC

Never commit confidential data here: investor names or terms, ARR / MRR / revenue / burn / runway or any internal financials, pricing or rate cards, customer or prospect names and contacts, call transcripts or quotes, CRM / Notion / Drive IDs, credentials, PHI, or personal finances. Skills that need any of that live in the private repo (`jpstack-private`). Use placeholders like `[Prospect]`, `$[X]`, `<ID>`. Before every commit, read the staged diff for confidential data, then `scripts/check-public.sh --staged` must pass (it also runs automatically on commit and push via the global git hooks). Never bypass with `--no-verify`.

## Skills

Every client RFI gets `/rfi-qa` when it is produced, before it is shared, and every time it is checked or edited: every fact matched to its source and double-checked. No exceptions.

### Founder operating system
| Command | What it does |
|---|---|
| `/chief-of-staff` | Morning briefing from CRM, meetings and outreach |
| `/weekly-review` | Weekly CEO dashboard across pipeline, meetings and outreach |
| `/weekly-retro` | Friday scorecard: revenue pace, deals, calls, outreach, content |
| `/pmf-pulse` | Multi-source PMF intelligence: calls, Reddit, job posts, competitors |
| `/product-insights` | Sprint planning: feature requests, bugs, RICE scores from calls |
| `/icp-research` | Derive or challenge an ICP from evidence |
| `/ops-metrics` | Weekly ops review for a verification or prior-auth team |
| `/team-feedback` | Format feedback for the platform team |

### Sales and events
| Command | What it does |
|---|---|
| `/meeting-prep` | One-page brief before a sales or customer call |
| `/meeting-followup` | Follow-up email, CRM notes and debrief after a call |
| `/rfi-qa` | Produce and QA every client RFI: every fact matched to its source, double-checked, no other company or NPI anywhere |
| `/win-loss` | Win-loss analysis across deals |
| `/one-pager-builder` | Single-page branded PDF brief for a prospect |
| `/conference-prep` | Pre-event: lead enrichment and curated agenda |
| `/post-conference-insights` | Post-event: branded PDF one-pager |
| `/post-conference-fup` | Post-event: segment contacts, build sequences |

### Healthcare
| Command | What it does |
|---|---|
| `/prior-auth-review` | Prior auth review demo using NPI / ICD-10 / CMS connectors |
| `/eligibility-check` | Real-time eligibility and benefits via Stedi (X12 270/271) |

### Marketing and content
| Command | What it does |
|---|---|
| `/site-review` | Website SEO and conversion audit |
| `/seo` | SEO operator on OpenSEO |
| `/google-ads` | Google Ads operating system for B2B healthcare |
| `/mobile-audit` | Measured mobile audit with headless Chromium |
| `/x-healthcare-posts` | X posts and threads for Healthcare AI audiences |
| `/linkedin-carousel-builder` | Branded carousel PDFs for LinkedIn |
| `/solum-health-brand` | Solum Health design system |

### Quality and engineering
| Command | What it does |
|---|---|
| `/task-triage` | Size planning, agents and review to task complexity and impact |
| `/codex-review` | Second-model code review with OpenAI Codex |
| `/fact-check` | Verify data claims before publishing |
| `/doc-conversion-qa` | QA for document format conversions |
| `/postmortem` | Capture and consult lessons from past failures |
| `/mac-performance-triage` | Diagnose a slow Mac |
| `/uscis-petition-review` | Accuracy review of an extraordinary-ability petition |
