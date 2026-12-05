# ADR-015: Traffic counts, and an alarm for when Fern is down

Part of the [architecture decisions](README.md).

**Decision:** two additions, both asked for on 2026-12-05.

- **Traffic:** the front Caddy writes a JSON access log, Vector counts it
  per site, and the dashboard shows page views, visitors, errors, speed,
  bots, top pages and countries for 24 hours, 7 days or 30 days.
  *Since 2026-12-05* the **Apps** page shows the sites too: each probed
  app with its website's last 24 h (matched by the host its probe asks),
  then a **Websites** card for the sites no probe covers. The Traffic
  page keeps the map, the countries and the top pages.
- **Heartbeat:** an alert that always fires, `FernHeartbeat`, goes from
  Alertmanager to healthchecks.io every minute. When the beats stop,
  healthchecks.io messages Arthur. It is the only alarm that works when
  the server, Docker or the monitoring itself is down.

## Traffic: the front Caddy's log, not Cloudflare's analytics

| Option | Verdict |
|---|---|
| **The front Caddy's access log, counted by Vector** | **Chosen.** Every site passes through that Caddy; Vector already runs; no account, no token |
| Cloudflare's analytics API | Only the proxied sites (two of five on 2026-12-05) and only what Cloudflare sees; needs an API token |
| A tracking script on each page (Plausible, Umami) | Changes every site, misses visitors who block scripts, and one more service with a database |
| Caddy's own `metrics` endpoint | Requests per site and status, but no pages, visitors, countries or bots |

**What is counted** (`deploy/vector/traffic.yaml`):

- A **page view** is a GET answered with HTML (or a 304 revisit) to a
  person: a user agent that isn't a known bot, and not this server's own
  probes (blackbox, the version check), which are counted apart.
- A **visitor** is one address and browser, per WIB day, per site. The key
  is hashed and kept only in Vector's memory (a dedupe cache). The
  dashboard shows visitors per day, averaged over the range: the same
  person on two days counts twice.
- **Countries** come from Cloudflare's `CF-IPCountry` header, so only the
  proxied sites have them.
- **Scanner hits** are requests for things that aren't there and that
  bots probe for (`.php`, `.env`, `/wp-`...).

**Privacy:** only counts reach VictoriaMetrics: no address, no query
string, no full user agent. The raw log stays in the front Caddy's config
volume, readable by root and Vector only, without query strings, and is
deleted after 7 days (`roll_keep_for`).

**Cost:** Vector's cap goes from 128 to 192 MB ([ADR-011](0011-memory-budget.md))
for the visitor cache and the new series. Paths are folded (`/orders/:n`)
and each label is capped at 500 values, past which it is dropped and the
count kept, so a scanner can't mint a series per request.

**Where the log lives:** the front Caddy writes it into its own config
volume, which Vector mounts read-only (`deploy/front-network.yaml`).
That needs no change to the front Caddy's container, only its Caddyfile,
applied with a reload: the other sites never go down.

## The heartbeat: an outside check, through Alertmanager

Fern can't report her own death: if the server stops, every alert stops
with it. Something outside has to notice the silence.

| Option | Verdict |
|---|---|
| **An always-firing alert, sent by Alertmanager to healthchecks.io** | **Chosen.** Proves the whole chain (vmalert evaluates, VictoriaMetrics answers, Alertmanager sends), free, and healthchecks.io can message on Telegram |
| A cron job that pings healthchecks.io | Proves only that the server and cron run, not that alerts can be sent |
| An uptime robot probing the dashboard | Proves the page is up, not that alerts flow; and it would need the gate opened |
| A second server watching this one | Costs money (the $0 constraint) |

**How it stops:** if vmalert can't evaluate (vmalert or VictoriaMetrics
down), it stops sending the alert, Alertmanager resolves it a few minutes
later, and the beats stop. If Alertmanager, Docker, the server or its
network is down, they stop at once. Telegram itself isn't covered: the
heartbeat doesn't go through it.

**Never news:** the heartbeat has its own route and receiver, so it never
reaches Telegram or the feed, and the dashboard doesn't count it as
firing. It shows instead as a **Heartbeat** pipeline check, red if the
alert is missing or silenced (a silence would set off the outside alarm).

**The ping address** is a secret (`secrets/heartbeat_url`): whoever holds
it can say Fern is alive.

**Tested:** the routing (`e2e/test_routes.py`), the rule
(`deploy/vmalert/tests/heartbeat_test.yml`), and end to end
(`e2e/test_e2e_4_heartbeat.py`): beats arrive every minute, never as a
Telegram message, stop when vmalert stops, and come back when it starts.
On the server, the drill in [the runbook](../runbooks/fern-heartbeat.md)
proves healthchecks.io's side.
