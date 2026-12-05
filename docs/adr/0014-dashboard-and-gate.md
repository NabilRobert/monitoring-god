# ADR-014: A dashboard, behind a daily-rotating login

Part of the [architecture decisions](README.md).

**Decision:** two small containers join the stack.

- **`dashboard`**: one page for everything Telegram reports, and what it
  doesn't. It shows what is firing, each app's probes, the host, every
  container grouped by compose project, systemd units, and the stack's own
  health. It also keeps a 30-day **copy of each Telegram message**.
- **`gate`**: a login in front of the dashboard, and of any other site that
  imports one Caddy snippet. **A new random username and password every
  morning**, sent to the Telegram chat. One sign-in covers every gated site
  under the parent domain.

Both are Python's standard library (as the Telegram stand-in in `e2e/` is:
[ADR-012](0012-frameworks-and-plain-code.md)). The page is Vue 3 and
TypeScript, built by Vite inside the image's first stage: no Node on the
server, and nothing but static files in the image that runs.

The page's other libraries are all free and open source, bundled into the
build, and loaded from the page's own origin, never another site: Lucide
icons (ISC), d3-geo, topojson-client and world-atlas for the traffic map
(ISC; the shapes are Natural Earth's, public domain), and the Plus Jakarta
Sans font (OFL). The CSP allows scripts, styles and fonts from `'self'`
only, so Vite is told never to inline an asset as a `data:` URL.

Components are styled with Tailwind CSS (MIT) utility classes, not
`<style>` blocks: it runs at build time only and writes one static
stylesheet, so it needs nothing from the CSP. The theme's tokens are
Tailwind theme variables (`web/src/styles/tokens.css`). What the page
works out from the API's data (headlines, counts, chart geometry) lives in
plain TypeScript under `web/src/model/`, so components only lay it out.

*Changed 2026-12-05:* each part has a page of its own (**Now**, **Apps**,
**Traffic**, **Server**, **Chat**, **Feed**), picked by the address's hash
(`#apps`), so a link, a bookmark and the back button land on the same
page (`web/src/composables/usePage.ts`). One long page had become too much
to scan. No router library: a hash and a list of six pages. A page's own
data (traffic, the chat, the feed) is fetched only while it's open.

## What this changes

- **NF2 (loopback only)** no longer holds for the dashboard: it's published
  at `monitor.<domain>` through the front Caddy, behind the gate. Neither
  container publishes a port: Caddy reaches them on `monitor_front`, a
  private network (`deploy/front-network.yaml`), as Framed is reached. So
  the NewListeningPort allow-list doesn't change.
- **NF6 (nothing stored beyond Alertmanager)** gains two SQLite files: the
  feed (30 days, then deleted) and the gate's current login (digests only)
  with its sessions.
- **The memory budget** grows by 80 MB, to 448 MB of caps
  ([ADR-011](0011-memory-budget.md)). Measured: dashboard 18 MiB, gate 17 MiB.

## The feed: a webhook beside each Telegram receiver

Alertmanager forgets an alert once it resolves, so it can't say what was
sent last week. Each of the four receivers in
`deploy/alertmanager/alertmanager.yml` gets a `webhook_configs` entry next
to its `telegram_configs`, with the same `send_resolved`. Same routing,
grouping and timing: one webhook call is one Telegram message. Alertmanager
retries each integration on its own, so a dashboard outage never holds back
a Telegram message. Only the dashboard's unpublished port 9095 takes the
webhook.

| Option | Verdict |
|---|---|
| **A webhook receiver beside each Telegram one** | **Chosen.** Exactly what Telegram got, with no change to routing |
| Read the chat back through the Telegram Bot API | Bots can't read their own sent messages; would need a user account |
| `ALERTS` series in VictoriaMetrics | vmalert's alerts only: the security events (Vector → Alertmanager) never pass through it, and grouping is lost |
| Alertmanager's own API | Active alerts only, nothing past 5 days of state |

## The login: why rotating, why sent outside Alertmanager

A fixed password on a public page is guessed, reused or leaked once and
works forever. A new one every morning, delivered only to the phone that
already gets the alerts, limits a leak to a day, and needs no account
anywhere (the $0 constraint).

- **Random, not chosen:** an 8-character username and a 16-character
  password from a 31-symbol alphabet (about 40 and 79 bits). With values that
  random, a salted HMAC-SHA256 is enough to keep them out of the database;
  slow hashing is for guessable passwords. Failed logins are rate-limited per
  address (5 in 15 minutes).
- **Delivery comes first:** the new login replaces the old only after
  Telegram has taken the message. If Telegram is down, the old one keeps
  working and the gate tries again every two minutes. A Telegram outage
  never locks anyone out.
- **Rotation signs everyone out.** Sessions belong to the login they were
  signed in with, and they end with it. Each sign-in sends a silent note
  to the chat, as SSH logins do. The previous login's message is deleted.
- **Not through Alertmanager** ([ADR-001](0001-alertmanager-only-delivery-path.md)
  is for alerts): a password sent as an alert would sit in Alertmanager's
  API, its notification log, and the dashboard's own feed. The gate calls
  the Bot API directly, with Alertmanager's bot token and chat ID files.

| Option | Verdict |
|---|---|
| **Own gate, forward_auth from Caddy** | **Chosen.** About 650 lines with tests beside them, no account, reusable by any site |
| Caddy `basic_auth` with a hash rewritten daily | Needs a cron job with write access to Caddy's config and a reload each day; browsers cache basic auth, so nobody is signed out |
| Cloudflare Access (email codes) | Free and strong, but an account and a second place to manage access |
| Tailscale, nothing public | The safest, but needs an app on every device; Arthur chose a plain URL |
| Authelia, Authentik | Full identity providers: 100–500 MB and a database for one user |

## Host state without the Docker socket

Container names, health, restarts and failed systemd units are only visible
on the host. `dashboard/collect_host.py` runs from cron every minute, as the
user that already runs Docker. It writes a JSON file that the dashboard
mounts read-only. No container gets the Docker socket, which is root on the
host. `docker inspect` also prints each container's environment, so the
collector copies an explicit list of fields, never `Config.Env` or `Mounts`
(tested).

## What the dashboard reports that no alert does

A stopped container that should be running, an unhealthy one, a failed
systemd unit, a stale host report. These show on the page as "seen here
only". Whether any should page belongs in a later slice, as alerts.
