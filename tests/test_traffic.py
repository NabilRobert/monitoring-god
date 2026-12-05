"""The Traffic section's numbers (dashboard/traffic.py), from a fake
VictoriaMetrics that answers each query by what it asks for."""

from typing import Any

import pytest

from dashboard import traffic
from dashboard.sources import Labels, SourceError, VictoriaMetrics

NOW = 1_796_400_000.0
SITE = "nabilrobert.my.id"
OTHER = "framed.my.id"


class TrafficVM(VictoriaMetrics):
    """Answers by the first key found in the query; records every query."""

    def __init__(self, answers: dict[str, list[tuple[Labels, float]]]) -> None:
        super().__init__("http://vm.invalid")
        self.answers = answers
        self.queries: list[str] = []

    def instant(self, query: str) -> list[tuple[Labels, float]]:
        self.queries.append(query)
        for key, rows in self.answers.items():
            if key in query:
                return rows
        return []

    def series(
        self, query: str, *, hours: float = 24, step_s: int = 600, now: float | None = None
    ) -> list[tuple[Labels, list[tuple[float, float]]]]:
        self.queries.append(query)
        end = NOW if now is None else now
        n = round(hours * 3600 / step_s) + 1
        return [({"site": SITE}, [(end - (n - 1 - i) * step_s, 2.4) for i in range(n)])]


def site(name: str) -> Labels:
    return {"site": name}


def busy_vm() -> TrafficVM:
    # Most specific keys first.
    return TrafficVM(
        {
            "topk(10": [
                ({"site": SITE, "path": "/projects"}, 12.0),
                ({"site": SITE, "path": "/"}, 30.0),
                ({"site": OTHER, "path": "/old"}, 0.2),
            ],
            "topk(250": [({"country": "ID"}, 40.0), ({"country": "SG"}, 2.0)],
            "tlast_over_time": [({}, 42.0)],
            "fern_http_page_duration_seconds_bucket": [(site(SITE), 0.12)],
            'class="5xx"': [(site(SITE), 2.0)],
            'agent="bot"': [(site(SITE), 50.0), (site(OTHER), 5.0)],
            'agent!="probe"': [(site(SITE), 200.0), (site(OTHER), 10.0)],
            "fern_http_visitors_total": [(site(SITE), 21.0), (site(OTHER), 7.0)],
            "fern_http_response_bytes_total": [(site(SITE), 1e6)],
            "fern_http_scanner_requests_total": [(site(OTHER), 3.0)],
            "fern_http_page_views_total": [(site(SITE), 42.0), (site(OTHER), 4.0)],
        }
    )


def test_each_site_gets_its_numbers_busiest_first() -> None:
    t = traffic.build(busy_vm(), "7d", NOW)
    assert [s["site"] for s in t["sites"]] == [SITE, OTHER]
    main = t["sites"][0]
    assert (main["views"], main["requests"], main["bytes"]) == (42, 200, 1_000_000)
    assert main["visitors_per_day"] == 3.0  # 21 visitors over 7 days
    assert main["error_ratio"] == pytest.approx(0.01)
    assert main["bot_ratio"] == pytest.approx(0.25)
    assert main["p95_s"] == 0.12
    other = t["sites"][1]
    assert other["scanner_hits"] == 3 and other["p95_s"] is None
    assert t["last_request_age_s"] == 42.0


def test_a_week_has_seven_daily_bars_ending_now() -> None:
    t = traffic.build(busy_vm(), "7d", NOW)
    bars: list[list[Any]] = t["sites"][0]["bars"]
    assert len(bars) == 7 and bars[-1] == [NOW, 2]
    assert t["step_s"] == 86400


def test_a_day_has_hourly_bars() -> None:
    vm = busy_vm()
    t = traffic.build(vm, "24h", NOW)
    assert len(t["sites"][0]["bars"]) == 24 and t["step_s"] == 3600
    assert any("[86400s]" in q for q in vm.queries)


def test_steps_without_data_are_zero_bars_so_a_new_site_still_has_a_full_chart() -> None:
    class OnlyNow(TrafficVM):
        def series(
            self, query: str, *, hours: float = 24, step_s: int = 600, now: float | None = None
        ) -> list[tuple[Labels, list[tuple[float, float]]]]:
            return [({"site": SITE}, [(NOW, 3.0)])]

    bars: list[list[Any]] = traffic.build(OnlyNow(busy_vm().answers), "24h", NOW)["sites"][0][
        "bars"
    ]
    assert len(bars) == 24
    assert bars[-1] == [NOW, 3] and bars[0] == [NOW - 23 * 3600, 0]
    assert sum(b[1] for b in bars) == 3


def test_a_site_with_requests_but_no_page_views_has_zero_bars() -> None:
    t = traffic.build(busy_vm(), "7d", NOW)
    other = t["sites"][1]  # the fake's view series answers only SITE
    assert [b[1] for b in other["bars"]] == [0] * 7


def test_top_pages_and_countries_are_sorted_and_skip_nothing_counts() -> None:
    t = traffic.build(busy_vm(), "30d", NOW)
    assert [p["path"] for p in t["top_pages"]] == ["/", "/projects"]
    assert [c["country"] for c in t["countries"]] == ["ID", "SG"]


def test_an_unknown_range_is_a_week_and_never_reaches_a_query() -> None:
    vm = busy_vm()
    t = traffic.build(vm, "1y]) or vector(1", NOW)
    assert t["range"] == "7d"
    assert all("vector(1)" not in q for q in vm.queries)


def test_no_traffic_yet_is_empty_not_an_error() -> None:
    t = traffic.build(TrafficVM({}), "7d", NOW)
    assert t["sites"] == [] and t["top_pages"] == [] and t["last_request_age_s"] is None


def test_victoriametrics_down_is_reported() -> None:
    class Down(TrafficVM):
        def instant(self, query: str) -> list[tuple[Labels, float]]:
            raise SourceError("victoriametrics:8428: URLError")

    t = traffic.build_or_error(Down({}), "24h", NOW)
    assert t["error"] == "victoriametrics:8428: URLError" and t["sites"] == []


# ---- One site's detail, for Fern's /traffic <site> ----

SHOP = "shop.example.org"


def summary(*sites: str) -> dict[str, Any]:
    return {"sites": [{"site": s, "views": 10} for s in sites]}


def test_a_site_s_detail_asks_for_its_own_top_pages_and_countries() -> None:
    vm = TrafficVM(
        {
            "sum by (path)": [
                ({"path": "/cart"}, 3.0),
                ({"path": "/"}, 9.0),
                ({"path": "/x"}, 0.2),
            ],
            "sum by (country)": [({"country": "ID"}, 8.0)],
        }
    )
    detail = traffic.site_detail(vm, summary(SHOP, "blog.example.org"), SHOP)
    assert detail["site"] == {"site": SHOP, "views": 10}
    assert detail["top_pages"] == [{"path": "/", "views": 9}, {"path": "/cart", "views": 3}]
    assert detail["countries"] == [{"country": "ID", "views": 8}]
    assert all(f'site="{SHOP}"' in q for q in vm.queries) and len(vm.queries) == 2


def test_a_site_the_summary_does_not_list_never_reaches_a_query() -> None:
    vm = TrafficVM({})
    detail = traffic.site_detail(vm, summary(SHOP), 'x"} or vector(1) or {a="')
    assert detail == {"site": None, "sites": [SHOP]}
    assert vm.queries == []


def test_a_site_name_is_escaped_in_its_query() -> None:
    odd = 'we"ird\\site'
    vm = TrafficVM({})
    traffic.site_detail(vm, summary(odd), odd)
    assert 'site="we\\"ird\\\\site"' in vm.queries[0]


def test_a_site_s_detail_passes_on_a_metrics_store_that_is_down() -> None:
    class DownVM(TrafficVM):
        def instant(self, query: str) -> list[tuple[Labels, float]]:
            raise SourceError("VictoriaMetrics didn't answer")

    assert traffic.site_detail_or_error(DownVM({}), summary(SHOP), SHOP) == {
        "site": None,
        "error": "VictoriaMetrics didn't answer",
    }
    assert traffic.site_detail_or_error(DownVM({}), {"error": "down", "sites": []}, SHOP) == {
        "site": None,
        "error": "down",
    }
