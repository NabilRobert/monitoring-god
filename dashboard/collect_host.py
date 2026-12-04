#!/usr/bin/env python3
"""What only the host can see, for the dashboard: each container's state,
health and restarts, chosen systemd units, failed units, and whether a
reboot is pending. Run by cron every minute (docs/runbook-dashboard.md):

    collect_host.py OUT.json [--units docker,ssh,...]

It writes OUT.json atomically, and the dashboard reads it through a
read-only mount, so no container gets the Docker socket (which is root on
the host). `docker inspect` also prints each container's environment,
which holds secrets: only the fields named in `container()` are copied.

Standard library only, and Python 3.12 (the host's), not the repo's 3.14.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, cast

DEFAULT_UNITS = ["docker", "containerd", "ssh", "cron"]


def run(*cmd: str) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=30).stdout


def obj(value: object) -> dict[str, Any]:
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def container(c: dict[str, Any]) -> dict[str, Any]:
    """The few fields the dashboard shows. Never Config.Env, never Mounts."""
    st = obj(c.get("State"))
    cfg = obj(c.get("Config"))
    labels = obj(cfg.get("Labels"))
    host_cfg = obj(c.get("HostConfig"))
    health = obj(st.get("Health")).get("Status")
    return {
        "id": str(c.get("Id", "")),
        "name": str(c.get("Name", "")).lstrip("/"),
        "image": str(cfg.get("Image", "")).split("@")[0],
        "project": str(labels.get("com.docker.compose.project", "")),
        "state": str(st.get("Status", "")),
        "health": str(health) if health else None,
        "started_at": str(st.get("StartedAt", "")),
        "exit_code": st.get("ExitCode"),
        "restarts": int(c.get("RestartCount") or 0),
        "restart_policy": str(obj(host_cfg.get("RestartPolicy")).get("Name", "")) or "no",
        "memory_limit": int(host_cfg.get("Memory") or 0) or None,
    }


def containers() -> list[dict[str, Any]]:
    ids = run("docker", "ps", "--all", "--quiet", "--no-trunc").split()
    if not ids:
        return []
    return [container(obj(c)) for c in json.loads(run("docker", "inspect", *ids))]


def units(names: list[str]) -> list[dict[str, str]]:
    # is-active prints one state per unit and exits non-zero if any is not
    # active: that's an answer, not an error.
    out = subprocess.run(
        ["systemctl", "is-active", *names], check=False, capture_output=True, text=True, timeout=30
    ).stdout.split()
    return [{"unit": n, "active": s} for n, s in zip(names, out, strict=False)]


def failed_units() -> list[str]:
    out = run("systemctl", "list-units", "--state=failed", "--no-legend", "--plain")
    return [line.split()[0] for line in out.splitlines() if line.strip()]


def report(unit_names: list[str]) -> dict[str, Any]:
    return {
        "generated_at": time.time(),
        "cpus": os.cpu_count(),
        "uptime_s": float(Path("/proc/uptime").read_text().split()[0]),
        "reboot_required": Path("/var/run/reboot-required").exists(),
        "containers": containers(),
        "units": units(unit_names),
        "failed_units": failed_units(),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[1])
    names = DEFAULT_UNITS
    if len(argv) >= 4 and argv[2] == "--units":
        names = [u for u in argv[3].split(",") if u]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(json.dumps(report(names)))
    tmp.chmod(0o644)  # the dashboard reads it as nobody
    tmp.replace(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
