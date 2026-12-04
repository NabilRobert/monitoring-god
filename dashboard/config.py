"""The dashboard's settings, read once from the environment (deploy/compose.yaml)."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    host_label: str
    db_path: Path
    host_state_path: Path
    vm_url: str
    am_url: str
    vmalert_url: str
    # The gate's verify URL. Caddy already sends every request through the
    # gate; the dashboard asks it again, so reaching the container some
    # other way doesn't skip the login. Empty turns the check off (tests).
    gate_verify_url: str
    ui_port: int
    hook_port: int


def load() -> Settings:
    env = os.environ.get
    return Settings(
        host_label=env("HOST_LABEL", "server"),
        db_path=Path(env("DASHBOARD_DB", "/data/dashboard.db")),
        host_state_path=Path(env("DASHBOARD_HOST_STATE", "/state/host.json")),
        vm_url=env("VM_URL", "http://victoriametrics:8428").rstrip("/"),
        am_url=env("AM_URL", "http://alertmanager:9093").rstrip("/"),
        vmalert_url=env("VMALERT_URL", "http://vmalert:8880").rstrip("/"),
        gate_verify_url=env("GATE_VERIFY_URL", "http://gate:8080/_gate/verify"),
        ui_port=int(env("DASHBOARD_UI_PORT", "8080")),
        hook_port=int(env("DASHBOARD_HOOK_PORT", "9095")),
    )
