# Deploy runbook: the dashboard and the gate

For Arthur, on the shared server, after the rest of the stack is running
([runbook-deploy.md](runbook-deploy.md)). About 30 minutes. Every step is
run by hand; the `sudo` ones are yours to type. Why it's built this way is in
[ADR-014](adr/0014-dashboard-and-gate.md).

**What gets installed:** two containers, read-only, no capabilities, no
published port:
- `gate` (32 MB cap): the daily login, and Fern's answers to commands in
  the chat (step 10);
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
5. **Alerts feed**: step 4's test message is there, and in **Chat with
   Fern** too, between your conversation with her.
6. Memory, after an hour: `docker stats --no-stream | grep -E 'gate|dashboard'`.
   Note the numbers in [ADR-011](adr/0011-memory-budget.md).

## 8. Traffic (ADR-015)

The front Caddy writes an access log into its config volume; Vector reads
it. Why it's built this way: [ADR-015](adr/0015-traffic-and-heartbeat.md).

1. Find the front Caddy's config volume (the one mounted at `/config`):
   `docker inspect <front-caddy> --format '{{range .Mounts}}{{.Name}} {{.Destination}}{{"\n"}}{{end}}'`.
   In `deploy/.env` add `FRONT_CADDY_CONFIG_VOLUME=<that name>`.
2. Make the log folder readable by Vector (user 65534); the file itself is
   written with mode 0644 *(changes the front Caddy)*:
   `docker exec <front-caddy> sh -c 'mkdir -p /config/logs && chmod 755 /config/logs'`
3. In the front Caddyfile (backup first), add this snippet at the top and
   `import access_log` as the first line of every site block:

   ```
   (access_log) {
   	log {
   		output file /config/logs/access.log {
   			roll_size 20MiB
   			roll_keep 5
   			roll_keep_for 168h
   			mode 0644
   		}
   		format filter {
   			request>uri regexp \?.*$ ""
   			request>headers>Cookie delete
   			request>headers>Authorization delete
   			request>headers>Referer delete
   			wrap json
   		}
   	}
   }
   ```

   Then copy it in and reload, so no site goes down:
   `docker cp Caddyfile <front-caddy>:/etc/caddy/Caddyfile && docker exec <front-caddy> caddy reload --config /etc/caddy/Caddyfile`
4. `docker compose up -d vector`, open any site, and within a minute:
   `docker compose exec vector wget -qO- 'http://victoriametrics:8428/api/v1/query?query=sum(fern_http_requests_total)'`
   returns a number. The dashboard's **Traffic** page fills in.

## 9. Fern's heartbeat (ADR-015)

An outside check that messages you when Fern goes silent
([runbooks/fern-heartbeat.md](runbooks/fern-heartbeat.md)).

1. Make a free account at healthchecks.io. Add a check named `Fern 🌸`:
   **Period 1 minute, Grace 4 minutes.** Under Integrations, add Telegram
   (and email, as a second way to reach you).
2. Copy the check's ping URL into the secrets *(yours to type)*:
   `sudo sh -c 'printf "%s\n" "<ping URL>" > secrets/heartbeat_url && chown 65534:65534 secrets/heartbeat_url && chmod 400 secrets/heartbeat_url'`
3. `docker compose up -d vmalert && docker compose restart alertmanager`.
   Within two minutes healthchecks.io shows the check **up**, and the
   dashboard's **Heartbeat** check is green.
4. Run the drill in [runbooks/fern-heartbeat.md](runbooks/fern-heartbeat.md):
   silence the heartbeat, wait for the "down" message, expire the silence,
   wait for "up".

## 10. Talking to Fern (ADR-016)

Fern answers `/status`, `/ping`, `/alerts`, `/feed`, `/apps`, `/check`,
`/server`, `/containers`, `/traffic`, `/logins`, `/login`, `/silence`,
`/silences`, `/unsilence` and `/help` ([ADR-016](adr/0016-fern-answers-commands.md)).
She runs inside the gate: no container of her own, no port, no Caddy
change.

1. Only if the chat is a group, not your private chat with the bot: add
   your own Telegram user ID to `deploy/.env` as `FERN_OWNER_ID=<id>`.
   In a private chat the chat ID is your user ID, and nothing is needed.
2. Rebuild the gate and the dashboard (it serves its state, messages and
   traffic counts to Fern on the internal port). If the old `fern`
   container from step 1 still runs, remove it first: two listeners on one
   bot take each other's messages.
   ```bash
   docker rm -f systems-monitoring-fern-1 2>/dev/null
   docker compose up -d --build gate dashboard
   docker compose ps gate                      # "healthy" within a minute
   docker compose logs gate | grep fern        # "Fern listens through the shared bot"
   ```
3. In the alerts' chat, type
   `/`: the fifteen commands appear in the menu. Send `/status`: an
   answer within a few seconds, with **Alerts**, **Apps**, **Server** and
   **Check apps** buttons. Tap **Check apps**, then an app: the message
   turns into the probe's result, with **Again**. Send
   `/silence SudoCommand 5m test`, tap **Silence**, then `/silences` and
   **Unsilence 1**: the silence comes and goes, as `amtool silence query`
   also shows.
4. Memory, after an hour: `docker stats --no-stream | grep gate`, under
   its 32 MB with Fern in it. Note it in [ADR-011](adr/0011-memory-budget.md).

## 11. The chat on the dashboard (ADR-017)

The gate copies the conversation to the dashboard as it happens: your
commands and taps, Fern's answers, her own events, and failed sign-ins.
The alerts already there are merged in ([ADR-017](adr/0017-chat-stream.md)).

1. Rebuild both: `docker compose up -d --build gate dashboard`.
2. Send Fern `/status` in Telegram. On the dashboard, **Chat with Fern**
   (the speech-bubble icon, or `#chat`) shows "Fern is listening for commands", then
   your `/status` and her answer within about 5 seconds.
3. Tap **Check apps** in Telegram: "Tapped Check apps" and the probe's
   result appear. Tap **Again**: the same message changes and says
   "edited".
4. The copy starts at this deploy: Telegram gives a bot no history, so
   nothing from before shows.

## Day to day

- **A new login now** (and everyone signed out):
  `docker compose exec gate python -m gate rotate`
- **The time it changes:** `GATE_ROTATE_AT` in `deploy/.env`, then
  `docker compose up -d gate`.
- **No login message this morning:** `docker compose logs gate`. "could not
  send" means Telegram refused or was down; yesterday's login still works,
  and the gate retries every two minutes.
- **Fern doesn't answer:** `docker compose logs gate | grep fern | tail`.
  - "getUpdates was refused", again and again: something else reads this
    bot's messages (another poller, such as an old `fern` container, or a
    webhook, perhaps Juku's on the shared bot). Only one can; see ADR-016.
    Fern doesn't delete a webhook herself.
  - "Fern's listener stopped; starting again in a minute", with a
    traceback: a bug. The gate carries on; the traceback says where.
  - "could not read new messages: getUpdates failed": Telegram is
    unreachable; Fern retries, backing off to a minute.
  - "skipped a message N s old": it took more than two minutes to arrive;
    send it again.
  - Nothing at all in the log for your message: it came from another user
    or chat than the one configured (`FERN_OWNER_ID`, `telegram_chat_id`).
  - Alerts and the morning login don't depend on Fern: they carry on.
- **The chat on the dashboard stops updating:** `docker compose logs gate |
  grep transcript`. "could not reach the dashboard's chat log" means the
  dashboard is down or restarting: the gate keeps up to 500 lines and
  posts them when it's back, and a note says if any were lost. Telegram
  itself is unaffected. To turn the copy off: `GATE_CHAT_LOG_URL=` in
  `deploy/.env`, then `docker compose up -d gate`.
- **"Host collector" red:** the cron line isn't running: see
  `deploy/state/collect.log`.
- **Taking it offline:** restore the Caddyfile backup and rebuild
  the front Caddy, then `docker compose stop gate dashboard`. To stop
  only Fern's commands: `FERN_LISTEN=false` in `deploy/.env`, then
  `docker compose up -d gate`.
