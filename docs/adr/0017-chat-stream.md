# ADR-017: The chat on the dashboard

Part of the [architecture decisions](README.md).

**Decision:** the dashboard shows the Telegram chat as a live stream, the
**Chat with Fern** section. It holds what Arthur types and taps, Fern's
answers (with their edits), the alerts, and Fern's and the gate's own
events. The gate copies each one to the dashboard as it happens. The page
looks again every 5 seconds and gets only what changed.

## Where the copy comes from

| Option | Verdict |
|---|---|
| **The gate copies what passes through it** | **Chosen.** Every message Fern sends, edits or deletes goes through `gate/telegram.py`, and every message and tap she reads goes through `gate/bot.py`. Both hand a copy to `gate/transcript.py`, which posts it to the dashboard |
| Ask Telegram for the chat's history | Not possible: the Bot API gives a bot no way to read a chat's past messages, only new ones as they arrive |
| Read the gate's log | The log has no message text, and parsing log lines would break whenever their wording changes |

So the copy **starts when the gate first ran with it** (2026-12-05). It
holds nothing from before that, and nothing another program sends through
the same bot (Juku's messages, say).

## What it holds

- **Arthur's messages and taps.** The text he typed, and the label of the
  button he tapped (taken from the message's own buttons).
- **Fern's messages:** every send, and every edit (**Again**, a silence
  confirmed). An edit replaces the message's copy and marks it edited. A
  deleted message (yesterday's login) stays, marked "deleted in Telegram".
- **The alerts:** the dashboard's existing copy of Alertmanager's messages
  ([ADR-014](0014-dashboard-and-gate.md)), merged in by time. Alertmanager
  sends them itself, so they never pass through the gate. The **Alerts**
  box hides them.
- **Events**, as small notes between the messages:
  - Fern started listening.
  - Telegram stopped answering her polls, and when it answers again. Each
    is noted once, not on every retry.
  - An answer that failed.
  - The listener restarting.
  - A message older than 2 minutes, skipped.
  - **Someone else writing to the bot,** with their user ID and name and
    the first 200 characters of what they wrote. Fern still doesn't
    answer them.
  - **A failed sign-in at the gate,** with the site and address, and when
    an address gets locked out.
  - Copies the gate lost while the dashboard was away (below).

## The rules

- **The login never leaves Telegram.** The morning login is copied with
  its username and password replaced by "only in Telegram" (`shown` in
  `Telegram.send`). Nothing else Fern sends holds a secret. A new message
  that ever does must pass `shown` too.
- **No HTML from the chat reaches the page as HTML.** The dashboard turns
  Telegram's HTML into blocks of styled text spans as it stores them
  (`dashboard/chat.py`). Vue lays those out as text, with no `v-html`.
  Only Telegram's own tags count. A link survives only to an `https://`
  address. Anything else keeps its text and loses its tag.
- **The page only reads.** Fern's buttons show as labels. Tapping or
  typing from the page would be a new way to act on the server from the
  web, so it stays out.
- **The gate comes first.** Copies go into a queue of 500 and a thread of
  their own posts them, so a slow or stopped dashboard never holds up Fern
  or a sign-in. While the dashboard is away (a deploy), copies wait and
  are posted when it's back. Past 500 the newest are dropped, and a note
  says how many.
- **Bounded:** 30 days, as the alert feed, and at most 10,000 rows
  whatever their age, so a flood of strangers or failed sign-ins can't
  fill the disk. Each post holds at most 100 events, with text, HTML and
  button labels cut to fixed lengths.

## Consequences

- **The copy arrives on the dashboard's unpublished port** (`POST /chat`,
  next to `/alertmanager`): any container of this stack, or the front
  Caddy, could post a fake line. That's the same exposure the webhook
  already has ([ADR-016](0016-fern-answers-commands.md)), and the page
  shows such a line as text, never as HTML.
- **The page reads it at `/api/chat`**, behind the gate like the rest of
  the page. `?seq=&alert=` returns what changed since the last look,
  `?before=` returns the page before a time.
- **Memory and disk:** a SQLite table next to the feed's. A busy day is a
  few hundred rows of a few KB each.
- **`GATE_CHAT_LOG_URL`** (default `http://dashboard:9095/chat`); empty
  turns the copy off.
- **Container logs are not here.** Showing every container's log needs a
  log store (Vector reading Docker's log files, plus a log database), about
  64 MB of the memory budget ([ADR-011](0011-memory-budget.md)). That's a
  separate decision. The dashboard must never get the Docker socket.
- **Tests:** unit tests for the copy on both sides (`tests/test_fern.py`,
  `tests/test_gate.py`, `tests/test_chat.py`), and an end-to-end test that
  a command and its answer reach the dashboard's database
  (`e2e/test_e2e_5_fern.py`).
