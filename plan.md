# Plan: talking to Fern from Telegram

Fern only talks today: alerts come from Alertmanager, the daily login from
the gate. This plan lets Arthur type commands to her in the same chat, like
a terminal: `/status`, `/check shop`, `/login`. Each command answers one
question Arthur has about the server, in one short message, often with
buttons for the next step, so most things take a tap instead of typing.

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
| `/alerts` | Each alert firing now: its name, since when, the app or user, and its runbook link | Alertmanager, through the dashboard's state | Read |
| `/feed [n]` | The last `n` messages Fern sent (default 5), with their times, to catch up after a quiet hour. A **5 more** button pages back | the dashboard's copy of the feed | Read |

### "Are my apps up?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/apps` | Each app: up or down, response time, uptime over 24 h, certificate days left, commits behind `main` | the dashboard's state | Read |
| `/check` | Buttons: one per app, and **All**. A tap probes now instead of waiting up to 30 s: up or down, HTTP code and response time. For right after a deploy | blackbox, asked directly | Read |
| `/check <app>` | The same for one app: `/check shop`. An unknown name gets the list below | blackbox, asked directly | Read |
| `/check list` | The names `/check` knows, one per line (the `app` labels in `targets/apps.yml`) | the probe targets | Read |

### "How's the server?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/server` | Memory, disk, load per CPU, swap, uptime, whether a reboot is needed, OOM kills in 24 h | the dashboard's state | Read |
| `/containers` | Only the containers that need a look (stopped when they should run, unhealthy, restarting), or "all running" | the dashboard's state | Read |

### "Who's visiting?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/traffic` | Page views per site in the last 24 h, and the three countries most visitors came from, with a button per site for its detail. The rest (errors, speed, bots, other ranges) stays on the dashboard | the dashboard's traffic counts | Read |
| `/traffic <site>` | One site in the last 24 h: page views, visitors, server errors, the slowest 5%, its top 3 pages and countries. `/traffic shop` works as well as `/traffic shop.example.org`: the first part of the name is enough. An unknown name gets the list below | the dashboard's traffic counts | Read |
| `/traffic list` | The sites with traffic counted, one per line | the dashboard's traffic counts | Read |

### "Who's been on the server?"

| Command | Answers with | Reads from | |
|---|---|---|---|
| `/logins [24h\|7d]` | The SSH logins and sudo alerts Fern sent in that range: who, from where, when. Buttons switch between **24 h** and **7 days** | the dashboard's copy of the feed | Read |

### "Let me in" and "Be quiet"

| Command | Does | | |
|---|---|---|---|
| `/login` | Asks first (**New login** / **Cancel**), since it signs everyone out. Then sends a new dashboard login (username, password, link) and pins it, as the morning one does. At most once every 10 minutes | the gate | **Acts** |
| `/silence <alert> <time> [why]` | Silences one alert for maintenance, at most 24 h: `/silence SudoCommand 1h upgrades` | Alertmanager | **Acts** |
| `/silences` | Lists the silences and when they end, each with an **Unsilence** button | Alertmanager | Read |
| `/unsilence <id>` | Ends a silence early | Alertmanager | **Acts** |
| `/help` | Every command, what it does, and an example (below). Anything Fern doesn't understand gets this too | | Read |

The commands also go in Telegram's `/` menu, each with its one-line
description, so nothing has to be remembered. Replies are short, calm and
silent, in Fern's voice.

### Buttons

Telegram's `/` menu suggests command names but nothing after them: it
offers `/check`, never `shop`. So where a command takes a choice, Fern
answers with buttons under her message (Telegram's inline keyboard), and
a tap does the rest. Typing the full command (`/check shop`) still works.

| After | Buttons | A tap |
|---|---|---|
| `/status` | **Alerts**, **Apps**, **Server**, **Check apps** | Answers as that command would |
| `/check` | One per app, and **All** | Probes it now |
| a `/check` result | **Again** | Probes the same again, in place: for watching an app come back after a deploy |
| `/traffic` | One per site | That site's detail, as `/traffic <site>` |
| `/feed` | **5 more** | The 5 messages before these |
| `/logins` | **24 h**, **7 days** | The same list for that range |
| `/silences` | **Unsilence** beside each | Ends that silence |
| `/login` | **New login**, **Cancel** | Rotates, or does nothing |

- **In place:** a tap edits Fern's message rather than adding a new one,
  where the answer replaces the question (**Again**, **5 more**, **24 h**),
  so the chat doesn't fill up with repeats.
- **Same rules as typing:** a tap counts only from Arthur, is checked
  again when it arrives (an app removed since gets "not probed any more"),
  and the **New login** button stops working 2 minutes after it was sent.
- **How:** each button carries a short tag (`check:shop`, at most 64
  bytes). The tap arrives through the same polling as messages, Fern
  acknowledges it so the button stops spinning, then answers. Nothing
  new to run or open.

### What `/help` says

```
Here's what I can do ~

Is everything OK?
/status — the headline: what's paging, what needs a look, apps up, memory, disk, load
/ping — whether I'm well myself: each part of the stack, my last heartbeat

Something fired
/alerts — every alert firing now, since when, with its runbook
/feed 10 — the last 10 messages I sent you (5 if you leave the number out)

Apps
/apps — each app: up or down, response time, uptime, certificate, version
/check — pick an app to probe right now (or all), e.g. after a deploy
/check shop — probe one app without picking
/check list — the app names I can check

Server
/server — memory, disk, load, swap, uptime, reboot needed
/containers — only the containers that need a look

Visitors
/traffic — page views per site today, and the top countries; tap a site for more
/traffic shop — one site today: views, visitors, errors, speed, top pages
/traffic list — the site names I count

On the server
/logins 7d — SSH logins and sudo alerts in the last 7 days (24h if you leave it out)

Access
/login — a new dashboard login, pinned. Asks first: it signs everyone out

Quiet
/silence SudoCommand 1h upgrades — mute one alert for a while (24h at most)
/silences — what's muted, and until when; tap to unmute
/unsilence 3 — unmute silence 3 early
```

Only the commands built so far are listed: `/help` grows with each step
below.

## What to build first

1. **`/status`, `/alerts`, `/check`, `/login`, `/help`:** the four questions
   asked most, and the login asked for by hand today. **Built**
   ([ADR-016](docs/adr/0016-fern-answers-commands.md)).
2. **`/apps`, `/server`, `/containers`, `/feed`, `/ping`:** the rest of the
   dashboard, in the chat. **Built.**
3. **`/traffic`, `/logins`:** nice to have. **Built.**
4. **`/silence`, `/silences`, `/unsilence`:** last, and only if Arthur wants
   them (see the rules below). **Built.**

Each step ships on its own. Every read command reuses what the dashboard
already works out (`dashboard/web/src/model/` has the same logic for the
page), so the chat and the page never disagree.

## How it works, briefly

- **Long polling:** Fern asks Telegram for new messages over outbound
  HTTPS. No port opens, nothing is added to Caddy, nothing new is
  reachable from outside. Python's standard library, as the gate is.
- **Where:** a thread in the gate (`python -m gate serve`), so `/login`
  reuses the gate's own rotation. The dashboard serves its state, traffic
  and feed to Fern on its internal port (9095), which no Caddy block
  routes to. (Step 1 shipped her own `fern` container; see below.)
- **Memory:** none more: the gate's 32 MB holds both (18.5 MiB measured).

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
  to serve incoming messages and button taps, and records the edits.

## To decide

1. **Which commands?** Cross out the ones you won't use; add any missing.
2. **32 MB for a `fern` container,** or a thread in the gate? *A thread
   in the gate, decided 2026-12-05.*
3. **Juku shares this bot** (ADR-002). If Juku ever reads messages from
   it, the two would steal each other's messages, and Fern needs her own
   bot. *The shared bot, decided 2026-12-05 (her own was built, then
   taken out): Juku must not read its messages.*
4. **Silences from the phone:** yes, or leave them to `amtool` on the
   server? *Yes, decided 2026-12-05: built with the rules above.*
