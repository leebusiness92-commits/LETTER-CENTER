# LETTER-CENTER

One reusable publishing engine that runs a portfolio of niche newsletters and websites.
A new publication is a new config folder. No code changes.

```
niche ideas ──► Opportunity Intelligence ──► scorecards ──► (you approve) ──► publications/<slug>/
                                                                                   │
  discover → research (web search) → write → fact-check ⟲ revise → SEO → distribution drafts
                                                                                   │
                                   human review → publish → static site + weekly newsletter
                                                                                   │
                         events, costs, revenue ──► Portfolio Controller ──► dashboard
```

## Quick start

```bash
pip install -e ".[dev]"
cp .env.example .env            # add ANTHROPIC_API_KEY; without it everything runs offline
lc run ai-tools-weekly -n 2     # discover topics and produce 2 articles
lc review                       # see what's waiting, with fact-check issues
lc show ai-tools-weekly <slug>  # read an article + its distribution drafts
lc approve ai-tools-weekly <slug>
lc publish                      # publish approved articles, rebuild sites into build/
lc newsletter                   # assemble + send the weekly issue (outbox/ for now)
lc report                       # metrics, scale/improve/pause/kill calls, build/dashboard/
```

Other commands:

```bash
lc niche "home espresso gear" "AI tools for accountants"   # score candidate niches
lc new my-niche                                             # new publication from the template
lc track my-niche signup 12 --source reddit                 # record events manually
lc track my-niche revenue 45 --stream affiliate
```

Phone hub (Letter Center on your phone, private to your Tailscale devices):

```bash
powershell -ExecutionPolicy Bypass -File scripts\install_hub.ps1   # start at logon + https://<pc>.ts.net:8443
lc hub pair                     # 6-digit code for a phone (or Phone in the desktop app)
lc hub status                   # address, running or not, paired phones
lc hub unpair <id>
```

## Layout

| Path | What it is |
|---|---|
| `publications/<slug>/publication.yaml` | Everything niche-specific: brand, audience, voice, sources, SEO targets, affiliates, channels |
| `src/lettercenter/agents/` | One file per agent: discovery, research, writer, factcheck, seo, distribution, opportunity |
| `src/lettercenter/pipeline.py` | Runs a topic through the agents and decides its status |
| `src/lettercenter/site.py` + `templates/` | Static site: branding, search, RSS, sitemap, structured data, affiliate links + disclosure |
| `src/lettercenter/newsletter.py` | Issue builder and the `EmailProvider` interface (file output now) |
| `src/lettercenter/controller.py` | Portfolio metrics and recommendations |
| `src/lettercenter/db.py` | SQLite: topics, articles, issues, events, costs, revenue |

## Safeguards built in

- **Fact-checking is a gate.** Every claim is checked against the research pack; invented links are caught
  by a deterministic check; failures go back for revision (max 2 rounds), then to a human or get blocked.
- **Human approval** stays on per publication (`review.require_human_approval`) until it's validated.
- **Every API call's cost is logged** against its publication, so profit on the dashboard is real.
- **Affiliate disclosure** appears automatically on any page with an affiliate link.
- Claude Opus 5.5 is used with server-side refusal fallbacks enabled; Haiku 5.5 handles cheap tasks.

## Not built yet (next steps)

- Real email adapters (Beehiiv / Buttondown / Resend) behind `EmailProvider`.
- Analytics import (Plausible/Umami) and affiliate-network import, instead of `lc track`.
- Scheduled runs: needs a persistent database (e.g. a hosted SQLite/Postgres) before cron jobs.
- Deploy `build/<slug>/` to Cloudflare Pages per publication.
- A/B experiments in the controller, once lists pass ~2,000 subscribers.
