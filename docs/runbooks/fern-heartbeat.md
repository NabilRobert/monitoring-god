# FernHeartbeat

**Means:** nothing by itself. This alert always fires, and Alertmanager
passes it to an outside check (healthchecks.io) every minute. It never
reaches Telegram or the dashboard's feed. **The alarm is its silence:**
when no beat arrives for a few minutes, healthchecks.io messages you that
"Fern 🌸" is down ([ADR-015](../adr/0015-traffic-and-heartbeat.md)).

The beats stop when any of these stops: the server, its network, Docker,
VictoriaMetrics, vmalert or Alertmanager. In that case Fern's own alerts
may not be working either.

## Fern is down (the outside check messaged you)

1. Can you reach the server at all (`ssh`)? If not, it's the server or its
   network: check the provider's console.
2. On the server, from `deploy/`: `docker compose ps`. Anything not `Up`?
3. `docker compose logs --tail 30 alertmanager`: a line about
   `heartbeat` or `notify` shows whether the beat was sent and refused.
4. A silence on `FernHeartbeat` stops the beats too:
   `docker compose exec alertmanager amtool silence query --alertmanager.url=http://127.0.0.1:9093`.
   The dashboard shows it as a red **Heartbeat** check.

## What to do

Start what is stopped (`docker compose up -d`). Then send the drill in
[test-alert.md](test-alert.md): it proves Telegram works again too.

## The drill: is the alarm itself working?

Monthly, or after changing the check. Silence the heartbeat for longer
than the check's period plus grace, *(changes the server)*:

```bash
docker compose exec alertmanager amtool silence add alertname=FernHeartbeat --duration=10m --comment="heartbeat drill" --alertmanager.url=http://127.0.0.1:9093
```

Within the check's period plus grace, healthchecks.io messages you that
Fern is down. Then expire the silence (`amtool silence expire <id>`): the
next beat marks the check up again, and it messages that too.

## Over when

healthchecks.io shows the check as **up**, and the dashboard's
**Heartbeat** check is green.
