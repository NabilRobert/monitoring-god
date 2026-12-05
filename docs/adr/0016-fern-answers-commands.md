# ADR-016: Fern answers commands in the chat

Part of the [architecture decisions](README.md).

**Decision:** Arthur can type commands to Fern in the alerts' Telegram
chat (`/status`, `/alerts`, `/check`, `/login`, `/help`; since step 2
`/apps`, `/server`, `/containers`, `/feed`, `/ping`; since step 3
`/traffic`, `/logins`; since step 4 `/silence`, `/silences`,
`/unsilence`), and tap the buttons under her answers. A thread in the
gate asks Telegram for new messages (long polling) and answers, through
the same bot the alerts come from. The commands and their order are in
[plan.md](../../plan.md).

*Changed 2026-12-05:* step 1 ran Fern in her own `fern` container. Arthur
chose a thread in the gate instead, for no extra memory. Her own bot was
built the same day and taken out again: Arthur kept the shared one. Both
below.

## How Fern hears the chat

| Option | Verdict |
|---|---|
| **Long polling (`getUpdates`), in a thread in the gate** | **Chosen** (since 2026-12-05). Outbound HTTPS only: no port, no Caddy block, nothing new reachable from outside. Standard library, as the gate is. 0 MB more: the gate peaked at 18.5 MiB of its 32 MB with Fern in it |
| The same loop in its own container (`python -m gate bot`) | What step 1 shipped: 32 MB more cap, and a bug in one can't touch the other. The way back if the gate's memory or stability ever suffers; the command is still there |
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
- **`/silence`, `/silences`, `/unsilence`:** Alertmanager's API
  (`/api/v2/silences`), as `amtool silence` does. The alert names a
  silence may name come from vmalert's rules (`/api/v1/rules`) and the
  five security alerts Vector raises.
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
- **Safe silences** (step 4). `/silence` asks first (**Silence** /
  **Cancel**; the button stops working after 2 minutes, and a restart
  forgets it). One alert name at a time, matched exactly, and only a name
  the rules define, so a typo can't silence nothing. 5 minutes to 24
  hours. Never `FernHeartbeat`: a silence on it sets off the outside
  "Fern is down" alarm ([ADR-015](0015-traffic-and-heartbeat.md)).
  Silences are made by "Fern (Telegram)", so `/silences` and `amtool`
  show where each came from. `/unsilence` only brings alerts back.
- **Detection only.** Nothing restarts, runs a shell, or touches a
  firewall, SSH or an account. `/login` and the silences are the only
  commands that change anything: the login only as the morning rotation
  already does, the silences only what Arthur hears, for a day at most.
- **The token stays out of logs,** as in the gate: a failed call logs the
  method and the error's type, never the URL.
- **The gate comes first.** Fern runs in the gate's process, so nothing
  she does may stop it: a message that breaks something is logged and
  skipped (the offset has already moved past it), an unreadable secret is
  a failed poll, and if the listener itself fails, `bot.supervise` starts
  it again a minute later. The gate's own threads (the web server, the
  morning rotation) don't wait on her.

## One bot, shared

| Option | Verdict |
|---|---|
| **The shared bot** (Alertmanager's, [ADR-002](0002-telegram-not-whatsapp.md)) | **Chosen** (2026-12-05). Alerts, answers and the pinned login in one chat; nothing to set up |
| Her own bot (`secrets/fern_bot_token`) | Built and removed the same day. It would keep Juku from ever taking her messages, and keep a leak of one token from reaching the other, at the cost of a second chat. The way to go if anything else ever needs to read the shared bot's messages |

## Consequences

- **Memory:** none more: Fern shares the gate's 32 MB
  ([ADR-011](0011-memory-budget.md)); the gate peaked at 18.5 MiB in the
  end-to-end run with every command. On her own (step 1) she took 11 MiB.
- **One poller per bot.** Telegram serves a bot's messages to one
  `getUpdates` caller, and not at all while a webhook is set. On the
  shared bot ([ADR-002](0002-telegram-not-whatsapp.md)), Juku reading
  its messages would take Fern's: then she needs her own bot. Fern never
  deletes a webhook: she logs "getUpdates was refused" and retries,
  backing off to a minute. Running the old `fern` container next to the
  gate would be two pollers: it's removed on deploy.
- **A stolen phone** could read what the chat already shows, probe the
  apps, and send a new login (which signs everyone out, and is pinned in
  the same chat the thief already has). Since step 4 it could also
  silence one alert at a time, for up to 24 hours: say, `SSHLogin` before
  using the server. That is the one new power, and why silences came last
  and stay narrow: each is visible in `/silences` and to `amtool`, never
  covers the heartbeat, and ends by itself within a day. If the phone is
  lost: `/silences` from another device, or
  `docker compose exec alertmanager amtool silence query`, and expire
  what you didn't make. Leaving step 4 out was the alternative.
- **The state, feed, logins and traffic without the gate's cookie,** on port 9095: reachable by
  this stack's containers and by the front Caddy, which shares
  `monitor_front` with the dashboard. That Caddy already sees every page
  a signed-in visitor opens, so this exposes nothing new to it; no Caddy
  block routes to the port, so nothing outside reaches it.
- **Long answers** are cut at a line before Telegram's 4096-character
  limit, with "… and more on the dashboard".
- **No healthcheck of her own.** In the gate, her state doesn't touch
  the gate's healthcheck: a Telegram outage shouldn't mark the login
  unhealthy. "Fern doesn't answer" is read in the gate's log (the
  dashboard runbook). Alerts still go through Alertmanager, unaffected.
- **The dashboard shows the conversation** as it happens, her events
  and failed sign-ins included ([ADR-017](0017-chat-stream.md)).
- **Tests:** unit tests for each command and tap (`tests/test_fern.py`),
  and an end-to-end test through the Telegram stand-in, which serves
  messages and taps the test writes and records every call
  (`e2e/test_e2e_5_fern.py`).

## Security review, 2026-12-05

Read through as she moved into the gate:

- **Who she answers:** only the configured chat and owner; button taps
  checked the same way; a tap without its message (inline mode) is
  dropped. Telegram vouches for the sender's ID.
- **What reaches Telegram's HTML:** every value from outside (alert
  labels and summaries, which can carry an SSH user name an attacker
  chose; site names, paths, container names, silence comments) is
  escaped; only an https runbook link becomes a link. Two values that
  weren't escaped (an unreadable alert time, the CPU count) now are.
- **What she reaches:** blackbox only for URLs the dashboard lists, a
  site name in a query only if the traffic counts list it (and escaped),
  a silence ID only if Alertmanager lists it (and URL-quoted).
- **Fixed:** an unexpected error in answering (not a Telegram one) used
  to end the listener; in the gate's process that mattered, so each
  update and the listener itself are now guarded (above).
- **Accepted:** the unauthenticated reads on port 9095 (above); the
  silence power a stolen phone gets (above); the gate mounts the whole
  `secrets/` folder, read-only, not only the files it reads
  (pre-existing, as the other services mount it).
- **Later the same day:** her own bot was taken out (above), with its
  menu-clearing call; she reads only `telegram_bot_token` and
  `telegram_chat_id`.
