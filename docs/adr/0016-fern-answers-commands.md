# ADR-016: Fern answers commands in the chat

Part of the [architecture decisions](README.md).

**Decision:** Arthur can type commands to Fern in the alerts' Telegram
chat (`/status`, `/alerts`, `/check`, `/login`, `/help`; since step 2
`/apps`, `/server`, `/containers`, `/feed`, `/ping`; since step 3
`/traffic`, `/logins`), and tap the buttons
under her answers. A small `fern` container, from the gate's image, asks
Telegram for new messages (long polling) and answers. The commands and
their order are in [plan.md](../../plan.md).

## How Fern hears the chat

| Option | Verdict |
|---|---|
| **Long polling (`getUpdates`), in its own container** | **Chosen.** Outbound HTTPS only: no port, no Caddy block, nothing new reachable from outside. Standard library, as the gate is |
| The same loop as a thread inside the gate | 0 MB more, but a bug in one would take the other down, and the login matters more than the chat. The fallback if memory gets short |
| A webhook through the front Caddy | Opens a public URL that has to check Telegram's secret header; one more Caddy block |
| A bot framework (python-telegram-bot, aiogram) | A dependency for what is about 200 lines with `urllib` ([ADR-012](0012-frameworks-and-plain-code.md)) |

## Where the answers come from

- **`/status`, `/alerts`, `/apps`, `/server`, `/containers`, `/ping`,
  `/check list`:** the dashboard's state, read on its unpublished port
  (`http://dashboard:9095/state`), so the chat and the page never
  disagree. The headline, thresholds and wording follow the page's
  (`dashboard/web/src/model/`, `gate/replies.py`).
- **`/feed`:** the dashboard's copy of the messages Fern sent, last 30
  days, on the same port (`/feed`, `?before=<id>` for **5 more**).
- **`/logins`:** the same copy, only the `SSHLogin`, `SudoCommand` and
  `SudoAuthFailure` messages, last 24 h or 7 days (`/logins?range=`).
  Each event once, by its `event_id`.
- **`/traffic`:** the dashboard's 24 h traffic counts ([ADR-015](0015-traffic-and-heartbeat.md)),
  the same the page shows (`/traffic`). One site's top pages and
  countries come from two fixed queries (`/traffic?site=`); only a site
  the 24 h counts list reaches a query, and its name is escaped.
- **`/check`:** blackbox, asked directly with the same `http_2xx` module
  the scrapes use, for the app's URL as the dashboard reports it. Fern
  never probes a URL typed in the chat: only the names the dashboard knows.
- **`/login`:** the gate's own rotation (`Auth.tick(force=True)`) on the
  shared database (`gate-data`), as `python -m gate rotate` does.

## The rules

- **Only Arthur.** A message counts only from the configured chat and from
  Arthur's user ID (`FERN_OWNER_ID`, which defaults to the chat ID: the
  same number in a private chat). Anyone else gets no answer, not even an
  error. Fern only ever writes to the configured chat.
- **Nothing old.** A message more than 2 minutes old when it arrives is
  skipped, so a `/login` typed during an outage doesn't fire later. The
  **New login** button stops working 2 minutes after it was sent.
- **`/login` asks first** (**New login** / **Cancel**), since it signs
  everyone out, and goes through at most once every 10 minutes
  (`FERN_LOGIN_EVERY_S`), the morning rotation included.
- **Detection only.** Nothing restarts, runs a shell, or touches a
  firewall, SSH or an account. `/login` is the one command that changes
  anything, and only what the morning rotation already changes.
- **The token stays out of logs,** as in the gate: a failed call logs the
  method and the error's type, never the URL.

## Consequences

- **Memory:** 32 MB more cap, the always-on total from 512 to 544 MB
  ([ADR-011](0011-memory-budget.md)). Measured: 12.5 MiB.
- **One poller per bot.** Telegram serves a bot's messages to one
  `getUpdates` caller, and not at all while a webhook is set. This bot is
  shared with Juku ([ADR-002](0002-telegram-not-whatsapp.md)), which only
  sends today. If Juku ever reads messages from it, the two would take each
  other's, and Fern needs her own bot. Fern never deletes a webhook: she
  logs "getUpdates was refused" and retries, backing off to a minute.
- **A stolen phone** could read what the chat already shows, probe the
  apps, and send a new login (which signs everyone out, and is pinned in
  the same chat the thief already has). It could not do anything the
  morning message doesn't already allow.
- **The state, feed, logins and traffic without the gate's cookie,** on port 9095: reachable by
  this stack's containers and by the front Caddy, which shares
  `monitor_front` with the dashboard. That Caddy already sees every page
  a signed-in visitor opens, so this exposes nothing new to it; no Caddy
  block routes to the port, so nothing outside reaches it. `fern` itself
  joins only the stack's own network.
- **Long answers** are cut at a line before Telegram's 4096-character
  limit, with "… and more on the dashboard".
- **Healthcheck:** `python -m gate alive` checks that the loop polled in
  the last 150 s. Unhealthy means Fern can't hear the chat; the dashboard
  flags the container. Alerts still go through Alertmanager, unaffected.
- **Tests:** unit tests for each command and tap (`tests/test_fern.py`),
  and an end-to-end test through the Telegram stand-in, which serves
  messages and taps the test writes and records every call
  (`e2e/test_e2e_5_fern.py`).
