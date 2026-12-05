"""Traffic per site: the counts Vector makes of the front Caddy's access log
(deploy/vector/traffic.yaml, ADR-015), read back from VictoriaMetrics.

Page views and visitors are people only: bots and this server's own probes
are counted apart. Fixed queries only; the range is one of three names."""

from typing import Any

from dashboard.sources import Labels, SourceError, VictoriaMetrics

# Range name -> (window, bar width), in seconds: hourly bars for a day,
# daily bars for a week or a month.
RANGES = {"24h": (86400, 3600), "7d": (7 * 86400, 86400), "30d": (30 * 86400, 86400)}
TOP_PAGES = 10
# Every country: the map shows them all, the list beside it the first few.
TOP_COUNTRIES = 250
VIEWS = "fern_http_page_views_total"
REQUESTS = "fern_http_requests_total"


def _by_site(rows: list[tuple[Labels, float]]) -> dict[str, float]:
    return {labels.get("site", ""): v for labels, v in rows}


def _ratio(part: float, whole: float) -> float | None:
    return part / whole if whole else None


def _every_step(
    points: list[tuple[float, float]], now: float, step_s: int, n: int
) -> list[list[float]]:
    """One bar per step, the last ending now. VictoriaMetrics leaves out the
    steps that had no data, so they come back as zero bars."""
    by_step = {round((now - t) / step_s): v for t, v in points}
    return [[now - k * step_s, round(by_step.get(k, 0))] for k in range(n - 1, -1, -1)]


def build(vm: VictoriaMetrics, range_name: str, now: float) -> dict[str, Any]:
    window_s, step_s = RANGES.get(range_name, RANGES["7d"])
    w = f"[{window_s}s]"

    def per_site(expr: str) -> dict[str, float]:
        return _by_site(vm.instant(f"sum by (site) (increase({expr}{w}))"))

    views = per_site(VIEWS)
    visitors = per_site("fern_http_visitors_total")
    requests = per_site(f'{REQUESTS}{{agent!="probe"}}')
    errors = per_site(f'{REQUESTS}{{agent!="probe",class="5xx"}}')
    bots = per_site(f'{REQUESTS}{{agent="bot"}}')
    sent = per_site("fern_http_response_bytes_total")
    scanners = per_site("fern_http_scanner_requests_total")
    p95 = _by_site(
        vm.instant(
            "histogram_quantile(0.95, sum by (site, le)"
            f" (increase(fern_http_page_duration_seconds_bucket{w})))"
        )
    )
    # One bar per step, the last ending now: increase over each step.
    n_bars = window_s // step_s
    bars = {
        labels.get("site", ""): points
        for labels, points in vm.series(
            f"sum by (site) (increase({VIEWS}[{step_s}s]))",
            hours=(n_bars - 1) * step_s / 3600,
            step_s=step_s,
            now=now,
        )
    }
    days = window_s / 86400

    sites = [
        {
            "site": site,
            "views": round(views.get(site, 0)),
            "visitors_per_day": round(visitors.get(site, 0) / days, 1),
            "requests": round(requests.get(site, 0)),
            "error_ratio": _ratio(errors.get(site, 0), requests.get(site, 0)),
            "bot_ratio": _ratio(bots.get(site, 0), requests.get(site, 0)),
            "p95_s": p95.get(site),
            "bytes": round(sent.get(site, 0)),
            "scanner_hits": round(scanners.get(site, 0)),
            "bars": _every_step(bars.get(site, []), now, step_s, n_bars),
        }
        for site in sorted(
            (s for s in requests if s), key=lambda s: (-views.get(s, 0), -requests[s], s)
        )
    ]

    pages = vm.instant(f"topk({TOP_PAGES}, sum by (site, path) (increase({VIEWS}{{path!=''}}{w})))")
    top_pages = [
        {"site": labels.get("site", ""), "path": labels.get("path", ""), "views": round(v)}
        for labels, v in sorted(pages, key=lambda row: -row[1])
        if round(v)
    ]
    by_country = vm.instant(
        f"topk({TOP_COUNTRIES}, sum by (country)"
        f" (increase(fern_http_page_views_by_country_total{w})))"
    )
    countries = [
        {"country": labels.get("country", "??"), "views": round(v)}
        for labels, v in sorted(by_country, key=lambda row: -row[1])
        if round(v)
    ]
    last = vm.scalar(f"time() - max(tlast_over_time({REQUESTS}[1d]))")

    return {
        "range": range_name if range_name in RANGES else "7d",
        "window_s": window_s,
        "step_s": step_s,
        "sites": sites,
        "top_pages": top_pages,
        "countries": countries,
        "last_request_age_s": last,
    }


def build_or_error(vm: VictoriaMetrics, range_name: str, now: float) -> dict[str, Any]:
    try:
        return build(vm, range_name, now)
    except SourceError as e:
        return {"range": range_name, "sites": [], "top_pages": [], "countries": [], "error": str(e)}


# One site's detail, for Fern's /traffic <site>: the top few of each.
SITE_TOP = 3
DAY = "[86400s]"


def site_detail(vm: VictoriaMetrics, summary: dict[str, Any], site: str) -> dict[str, Any]:
    """One site in the last 24 h: its row from the 24 h summary, and its top
    pages and countries. Only a site the summary lists reaches a query."""
    rows: list[dict[str, Any]] = summary.get("sites") or []
    row = next((r for r in rows if r.get("site") == site), None)
    if row is None:
        return {"site": None, "sites": [r.get("site") for r in rows]}
    match = 'site="' + site.replace("\\", "\\\\").replace('"', '\\"') + '"'
    pages = vm.instant(
        f"topk({SITE_TOP}, sum by (path) (increase({VIEWS}{{{match},path!=''}}{DAY})))"
    )
    countries = vm.instant(
        f"topk({SITE_TOP}, sum by (country)"
        f" (increase(fern_http_page_views_by_country_total{{{match}}}{DAY})))"
    )
    return {
        "site": row,
        "top_pages": [
            {"path": labels.get("path", ""), "views": round(v)}
            for labels, v in sorted(pages, key=lambda r: -r[1])
            if round(v)
        ],
        "countries": [
            {"country": labels.get("country", "??"), "views": round(v)}
            for labels, v in sorted(countries, key=lambda r: -r[1])
            if round(v)
        ],
    }


def site_detail_or_error(vm: VictoriaMetrics, summary: dict[str, Any], site: str) -> dict[str, Any]:
    if summary.get("error"):
        return {"site": None, "error": summary["error"]}
    try:
        return site_detail(vm, summary, site)
    except SourceError as e:
        return {"site": None, "error": str(e)}
