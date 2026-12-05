# ADR-011: Memory budget

Part of the [architecture decisions](README.md).

| Container | Cap | Slice |
|---|---|---|
| `alertmanager` | 48 MB | 1 |
| `vector` (security detection; host metrics from slice 3; the version check, ADR-013; traffic, ADR-015) | 192 MB | 1 |
| `victoriametrics` | 128 MB | 3 |
| `vmalert` | 32 MB | 3 |
| `blackbox` | 32 MB | 3 |
| `gate` (the daily login, ADR-014) | 32 MB | dashboard |
| `dashboard` (ADR-014) | 48 MB | dashboard |
| **Always-on total** | **512 MB** (544 while Fern had her own container, 448 before traffic, 368 before the dashboard; NF1 said at most 384) | |
| `slo-check` (runs every 5 min for seconds, then exits) | 48 MB | 5 |
| **Peak, while `slo-check` runs** | **560 MB: over budget (open, below)** | |

*Measured in slice 3's end-to-end run (Docker Desktop, arm64), peak:*
Vector 95.5 MiB (74–79 steady; it was capped at 96 MB, too tight, so
raised to 128; 107 MiB with the version check, ADR-013), VictoriaMetrics 106 MiB (it fills its cache allowance on
purpose), Alertmanager 19.8, blackbox 16.5, vmalert 14.9.

**The dashboard, 2026-12-04:** Arthur asked for a page on top of the
Telegram alerts. Its two containers add 80 MB of caps, past NF1's 384 MB.
The server has 7.4 GiB with about 5.8 GiB available, so the budget rises
to 448 MB rather than cutting a detector. Measured in the preview: dashboard
18 MiB, gate 17 MiB, both well under their caps. **Cut order** puts the
dashboard and gate first: alerts still reach Telegram without them.

**Traffic, 2026-12-05** ([ADR-015](0015-traffic-and-heartbeat.md)): Vector
also counts the front Caddy's access log, with a cache of up to 50,000
visitor keys. Its cap rises from 128 to 192 MB, the total to 512 MB.
Vector stood at 98 MiB of 128 before. **Cut order:** the traffic
pipeline goes first (drop `traffic.yaml` from Vector's command); the
security detection never.

**Fern's commands, 2026-12-05** ([ADR-016](0016-fern-answers-commands.md)):
a `fern` container from the gate's image answers Arthur's commands in
the chat. 32 MB more cap, the total to 544 MB; measured 12.5 MiB in the
test stack. **Cut order:** `fern` goes first, before the dashboard and
the gate (`docker compose stop fern`): only the commands stop, alerts and
the morning login carry on. Or it becomes a thread in the gate, for 0 MB.

*Since 2026-12-05 it is:* Arthur chose the thread. Fern runs inside the
gate, whose cap stays 32 MB: it peaked at 18.5 MiB with every command in
the end-to-end run. The total is back to 512 MB. **Cut order:** set
`FERN_LISTEN=false` in `deploy/.env` to stop the commands alone.

**Open for slice 5:** with `slo-check` the peak is 416 MB. Either the
budget rises to about 420 MB, or `slo-check` is measured and fits in
what's left (16 MB, unlikely for Python), or blackbox and vmalert drop
to 24 MB each (both peaked under 17 MiB). To decide with `slo-check`'s
measured memory.

*Correction, 2026-10-28:* the first version of this table said 336 MB
with node_exporter and the custom watcher; its rows added up to 384, and
with Vector's larger cap they would have come to 432, over budget.
Dropping node_exporter ([ADR-005](0005-victoriametrics-host-metrics-from-vector.md)) brings it back.
| `glitchtip` and its database: **not deployed**, it failed [ADR-004](0004-glitchtip-behind-memory-gate.md)'s gate | 256 MB was the gate | 4 |

Every cap is a hard `mem_limit`. Idle and busy memory are measured on the
server once deployed and published next to these numbers.

**Cut order if the server is short of memory** (decided now, not under
pressure): GlitchTip first; then VictoriaMetrics and `vmalert`, replaced
by Gatus alone (uptime and certificates only), with Vector's host metrics
turned off.
**Never cut** the security detector or Alertmanager.
