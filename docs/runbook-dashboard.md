# Deploy runbook: the dashboard and the gate

For Arthur, on the shared server, after the rest of the stack is running
([runbook-deploy.md](runbook-deploy.md)). About 30 minutes. Every step is
run by hand; the `sudo` ones are yours to type. Why it's built this way is in
[ADR-014](adr/0014-dashboard-and-gate.md).

**What gets installed:** two containers, read-only, no capabilities, no
published port:
- `gate` (32 MB cap): the daily login;
- `dashboard` (48 MB cap): the page, and the copy of each Telegram message.

Plus a cron line for the host collector, a private Docker network shared
with the front Caddy, a DNS record, and a block in the front Caddyfile.

`<domain>` below is the parent domain the sites live under, and `monitor`
the dashboard's name under it. Neither goes in a committed file.

## 1. The host collector

```bash
cd ~/systems-monitoring/deploy
mkdir -p state           # must exist before compose starts, or Docker makes it root's
/usr/bin/python3 ../dashboard/collect_host.py state/host.json \
  --units docker,containerd,ssh,cron,<your-units>
python3 -m json.tool state/host.json | head -20    # containers and units listed
crontab -e
```

Add this line (one line), with the units you want watched in place of `<your-units>`:

```
* * * * * /usr/bin/python3 /home/ubuntu/systems-monitoring/dashboard/collect_host.py /home/ubuntu/systems-monitoring/deploy/state/host.json --units docker,containerd,ssh,cron,<your-units> 2>>/home/ubuntu/systems-monitoring/deploy/state/collect.log
```

Any other unit that fails shows up anyway (`systemctl --failed`).

## 2. The private network and the settings

```bash
docker network create monitor_front
```

In `deploy/.env` add:

```
COMPOSE_FILE=compose.yaml:front-network.yaml
GATE_COOKIE_DOMAIN=<domain>
GATE_LINK=https://monitor.<domain>
# GATE_ROTATE_AT=07:00   (WIB, the default)
```

`GATE_COOKIE_DOMAIN` makes one sign-in cover every gated site under
`<domain>`. Leave it out to keep each site's sign-in separate.
`GATE_LINK` puts that link under the login in the Telegram message.

## 3. Start them

```bash
docker compose up -d --build gate dashboard
docker compose ps gate dashboard            # both "healthy" within a minute
docker compose logs gate | tail -3          # "login rotated, valid until ..."
```

**Look:** the Telegram chat has a silent "🔑 Today's login" message with a
username and a password.

## 4. Alertmanager copies each message to the dashboard

`deploy/alertmanager/alertmanager.yml` already has the webhooks in this
branch. Reload Alertmanager to read them:

```bash
docker compose restart alertmanager
docker compose logs alertmanager | tail -5   # no "error"
```

Test it with the delivery test ([runbooks/test-alert.md](runbooks/test-alert.md)).
The message arrives in Telegram and appears in the dashboard's feed (step 7).

## 5. DNS

In Cloudflare, add `monitor` as a **proxied** CNAME to `<domain>`, as for
the other proxied sites. It must be proxied: the Caddy block below refuses anything that
didn't come through Cloudflare, so nobody can get around Cloudflare to the
login page.

## 6. The front Caddy

The front Caddy is the container that serves your sites on ports 80 and 443
(`<front-caddy-dir>` is its deploy folder, `<front-caddy>` its container).
Two changes, with a backup first:

```bash
cd <front-caddy-dir>
cp Caddyfile Caddyfile.bak-$(date +%Y%m%d-%H%M%S)
cp compose.yaml compose.yaml.bak-$(date +%Y%m%d-%H%M%S)
```

**compose.yaml:** add `monitor_front` beside `framed_front`:

```yaml
    networks: [default, framed_front, monitor_front]
...
networks:
  framed_front:
    external: true
  monitor_front:
    external: true
```

**Caddyfile:** add the snippet once, at the top, then one block per gated
site. The Cloudflare ranges are the same as in Framed's block.

```
# The gate (~/systems-monitoring, ADR-014): `import gated <upstream>` puts a
# site behind the daily Telegram login.
(gated) {
	@not_cloudflare not remote_ip 173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 108.162.192.0/18 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 162.158.0.0/15 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22 2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 2a06:98c0::/29 2c0f:f248::/32
	# route keeps this order: Caddy otherwise runs handle before abort,
	# and the abort would never be reached.
	route {
		abort @not_cloudflare
		handle /_gate/* {
			reverse_proxy gate:8080 {
				header_up X-Gate-Client-IP {http.request.header.CF-Connecting-IP}
			}
		}
		handle {
			forward_auth gate:8080 {
				uri /_gate/verify
			}
			reverse_proxy {args[0]}
		}
	}
}

monitor.<domain> {
	import gated dashboard:8080
}
```

The image copies the Caddyfile in at build time, so rebuild:

```bash
docker compose up -d --build
docker exec <front-caddy> caddy validate --config /etc/caddy/Caddyfile
```

**To gate another site later:** inside its block, replace
`reverse_proxy <upstream>` with `import gated <upstream>`. If its upstream
is a host port (`172.18.0.1:8092`), that works as is.

## 7. Check it end to end

1. Open `https://monitor.<domain>` on the phone: the sign-in page.
   From the server, `curl -sk --resolve monitor.<domain>:443:127.0.0.1
   https://monitor.<domain>/` must fail (code `000`): Caddy refuses
   anything that didn't come through Cloudflare.
2. A wrong password: "don't match", and still the sign-in page.
3. Today's username and password from Telegram: the dashboard. A silent
   "🔓 Gate sign-in" note arrives.
4. **Monitoring**: every line green, "Host collector" included.
5. **Alerts feed**: step 4's test message is there.
6. Memory, after an hour: `docker stats --no-stream | grep -E 'gate|dashboard'`.
   Note the numbers in [ADR-011](adr/0011-memory-budget.md).

## Day to day

- **A new login now** (and everyone signed out):
  `docker compose exec gate python -m gate rotate`
- **The time it changes:** `GATE_ROTATE_AT` in `deploy/.env`, then
  `docker compose up -d gate`.
- **No login message this morning:** `docker compose logs gate`. "could not
  send" means Telegram refused or was down; yesterday's login still works,
  and the gate retries every two minutes.
- **"Host collector" red:** the cron line isn't running: see
  `deploy/state/collect.log`.
- **Taking it offline:** restore the Caddyfile backup and rebuild
  the front Caddy, then `docker compose stop gate dashboard`.
