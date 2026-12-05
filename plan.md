# Plan: talking to Fern from Telegram

Fern only talks today: alerts come from Alertmanager, the daily login from
the gate. This plan lets Arthur type commands to her in the same chat, like
a terminal: `/status`, `/check shop`, `/login`. Each command answers one
question Arthur has about the server, in one short message.

## The commands, by what Arthur wants to know

**Read** means it only answers. **Acts** means it changes something.

### "Is everything OK?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/status` | The headline: all normal, or how many things are paging and need a look; apps up; memory, disk and load | the dashboard's state | Read |
| `/ping` | Whether Fern herself is well: each part of the stack up, the last heartbeat, how old the host metrics are | the dashboard's state (its Monitoring checks) | Read |

### "Something fired: what is it?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/alerts` | Each alert firing now: its name, since when, the app or user, and its runbook link | Alertmanager | Read |
| `/feed [n]` | The last `n` messages Fern sent (default 5), with their times, to catch up after a quiet hour | the dashboard's copy of the feed | Read |

### "Are my apps up?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/apps` | Each app: up or down, response time, uptime over 24 h, certificate days left, commits behind `main` | the dashboard's state | Read |
| `/check [app]` | Probes now instead of waiting up to 30 s: up or down, HTTP code and response time, for one app or all of them. For right after a deploy | blackbox, asked directly | Read |

### "How's the server?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/server` | Memory, disk, load per CPU, swap, uptime, whether a reboot is needed, OOM kills in 24 h | the dashboard's state | Read |
| `/containers` | Only the containers that need a look (stopped when they should run, unhealthy, restarting), or "all running" | the dashboard's state | Read |

### "Who's visiting?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/traffic [24h\|7d\|30d]` | Page views per site, server errors, the slowest 5%, the top countries | the dashboard's traffic counts | Read |

### "Who's been on the server?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/logins [24h\|7d]` | The SSH logins and sudo alerts Fern sent in that range: who, from where, when | the dashboard's copy of the feed | Read |

### "Let me in" and "Be quiet"

| Command | Does | | |
|---|---|---|---|
| `/login` | Sends a new dashboard login (username, password, link) and pins it, as the morning one does. Signs everyone out. At most once every 10 minutes | the gate | **Acts** |
| `/silence <alert> <time> [why]` | Silences one alert for maintenance, at most 24 h: `/silence SudoCommand 1h upgrades` | Alertmanager | **Acts** |
| `/silences` | Lists the silences and when they end | Alertmanager | Read |
| `/unsilence <id>` | Ends a silence early | Alertmanager | **Acts** |
| `/help` | The list above, one line each | | Read |

The commands also go in Telegram's `/` menu, so nothing has to be
remembered. Replies are short, calm and silent, in Fern's voice.

## What to build first

1. **`/status`, `/alerts`, `/check`, `/login`, `/help`:** the four questions
   asked most, and the login asked for by hand today.
2. **`/apps`, `/server`, `/containers`, `/feed`, `/ping`:** the rest of the
   dashboard, in the chat.
3. **`/traffic`, `/logins`:** nice to have.
4. **`/silence`, `/silences`, `/unsilence`:** last, and only if Arthur wants
   them (see the rules below).

Each step ships on its own. Every read command reuses what the dashboard
already works out (`dashboard/web/src/model/` has the same logic for the
page), so the chat and the page never disagree.

## How it works, briefly

- **Long polling:** Fern asks Telegram for new messages over outbound
  HTTPS. No port opens, nothing is added to Caddy, nothing new is
  reachable from outside. Python's standard library, as the gate is.
- **Where:** a small `fern` container from the gate's image
  (`python -m gate bot`), so `/login` reuses the gate's own rotation. The
  dashboard serves its state, traffic and feed to Fern on its internal
  port (9095), which no Caddy block routes to.
- **Memory:** a 32 MB cap (the same image measured 17 MiB), taking the
  always-on total from 512 to 544 MB. Or a thread inside the gate, for
  0 MB more, if memory matters more than keeping the two apart.

## The rules

- **Only Arthur.** Fern acts only on messages from Arthur's chat and user
  ID. Anyone else gets no answer, not even an error.
- **Nothing old.** A message more than 2 minutes old when Fern reads it is
  skipped, so a `/login` typed during an outage doesn't fire later.
- **Detection only.** No command restarts anything, runs a shell, or
  touches a firewall, SSH or an account.
- **Safe silences.** One alert name at a time, 24 h at most, and never
  `FernHeartbeat` (silencing it would trigger a false "Fern is down").
  Silences are the one thing a stolen phone couldn't do before, so they
  come last and are optional.
- **Tested twice,** as every alert is: unit tests for each command, and
  an end-to-end test through the Telegram stand-in in `e2e/`, which learns
  to serve incoming messages.

## To decide

1. **Which commands?** Cross out the ones you won't use; add any missing.
2. **32 MB for a `fern` container,** or a thread in the gate?
3. **Juku shares this bot** (ADR-002). If Juku ever reads messages from
   it, the two would steal each other's messages, and Fern needs her own
   bot.
4. **Silences from the phone:** yes, or leave them to `amtool` on the
   server?
