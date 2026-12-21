"""scripts/valuation_snapshot.py: the frozen-input harness of
docs/REPORT_FIX_PLAN.md §2.1. Offline: the fetch is replaced, while
``compute_facts`` and ``valuation.build`` run for real.
"""

import json

import numpy as np
import pytest

import valuation_snapshot as vs
from analysis.context import valuation as V
from analysis.data import report_inputs
from analysis.data import sources

INFO = {"marketCap": 1000e9, "forwardEps": 4.0, "bookValue": 20.0, "quoteType": "EQUITY",
        "targetMeanPrice": 150.0, "numberOfAnalystOpinions": 30, "sector": "Technology",
        "currency": "USD", "financialCurrency": "USD", "beta": 1.2}
STMT = {"revenue_ttm": 100e9, "op_margin_ttm": 0.30, "revenue_growth_ttm": 0.20,
        "da_ttm": 5e9, "capex_ttm": 6e9, "ebitda_ttm": 35e9, "net_cash": 10e9,
        "roic_ttm": 0.25, "op_margin_history": [0.20, 0.25, 0.28]}
PEERS = [{"ticker": "AAA", "forwardPE": 20.0, "enterpriseToEbitda": 15.0},
         {"ticker": "BBB", "forwardPE": 30.0, "enterpriseToEbitda": 25.0}]
WACC = {"wacc": 0.10, "tax_rate": 0.20}


def test_plain_turns_numpy_into_json():
    out = vs._plain({"a": np.float64(1.5), "b": [np.int64(2), (3, None)], "c": float("nan")})
    assert out["a"] == 1.5 and out["b"] == [2, [3, None]]
    json.dumps(out)                      # NaN stays NaN, as json allows


def test_freeze_records_what_build_was_called_with(monkeypatch, tmp_path):
    seen = {}
    real = V.build

    def recording(*args, **kwargs):
        seen["args"] = args
        return real(*args, **kwargs)

    monkeypatch.setattr(sources, "fetch_data", lambda t: {"ticker": t, "info": INFO, "price_now": 100.0,
                                                          "price_date": "2026-12-18", "hist": None})
    monkeypatch.setattr(report_inputs, "gather", lambda t, info: {"bars": [], "store_rows": [],
                                                                   "peers": PEERS, "status": {}})
    monkeypatch.setattr(report_inputs, "prefer_newer_close", lambda data, bars: None)
    monkeypatch.setattr(V, "build", recording)
    vs.freeze(tmp_path, ["TEST"])
    frozen = json.loads((tmp_path / "test.json").read_text(encoding="utf-8"))
    assert [frozen[k] for k in ("key", "price", "rate")] == [seen["args"][0], 100.0, 1.0]
    assert frozen["peers"] == PEERS and frozen["_price_date"] == "2026-12-18"
    assert json.loads((tmp_path / "_meta.json").read_text())["tickers"]["TEST"].startswith("price_date")


def test_a_fund_is_recorded_as_such_and_not_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(vs, "capture_build_args", lambda t: None)
    vs.freeze(tmp_path, ["QQQ"])
    assert not (tmp_path / "qqq.json").exists()
    assert json.loads((tmp_path / "_meta.json").read_text())["tickers"]["QQQ"] == "fund"


def test_one_failed_fetch_does_not_lose_the_others(monkeypatch, tmp_path):
    def capture(t):
        if t == "BAD":
            raise RuntimeError("404")
        return {"key": t.lower(), "info": INFO, "stmt": STMT, "wacc": WACC, "peers": PEERS,
                "price": 100.0, "rate": 1.0}
    monkeypatch.setattr(vs, "capture_build_args", capture)
    vs.freeze(tmp_path, ["BAD", "GOOD"])
    assert (tmp_path / "good.json").exists()
    assert "404" in json.loads((tmp_path / "_meta.json").read_text())["tickers"]["BAD"]


def frozen_set(tmp_path, price=100.0):
    args = {"key": "test", "info": INFO, "stmt": STMT, "wacc": WACC, "peers": PEERS,
            "price": price, "rate": 1.0}
    (tmp_path / "test.json").write_text(json.dumps(args), encoding="utf-8")
    (tmp_path / "_meta.json").write_text("{}", encoding="utf-8")
    return args


def test_run_replays_build_exactly(tmp_path):
    args = frozen_set(tmp_path)
    rows = vs.run(tmp_path, tmp_path / "out.csv")
    v = V.build(*(args[k] for k in vs.BUILD_ARGS))
    assert len(rows) == 1
    assert rows[0]["valuation"] == V.summary(v) and rows[0]["fair_value"] == v["fair_value"]
    assert rows[0]["rating"] == v["rating"]
    assert rows[0]["dcf_gap_pct"] == round((v["dcf"]["value"] / 100.0 - 1) * 100, 1)


def test_diff_reports_only_the_changed_tickers(tmp_path, capsys):
    frozen_set(tmp_path)
    vs.run(tmp_path, tmp_path / "a.csv")
    assert vs.diff(tmp_path / "a.csv", tmp_path / "a.csv") == 0
    frozen_set(tmp_path, price=300.0)
    vs.run(tmp_path, tmp_path / "b.csv")
    assert vs.diff(tmp_path / "a.csv", tmp_path / "b.csv") == 1
    assert "mos_pct" in capsys.readouterr().out


def test_check_compares_with_the_latest_reports_front_matter(tmp_path, monkeypatch):
    frozen_set(tmp_path)
    rows = vs.run(tmp_path, tmp_path / "s.csv")
    r = rows[0]
    reports = tmp_path / "reports"
    (reports / "test").mkdir(parents=True)
    fm = (f'---\nvaluation: "{r["valuation"]}"\nfair_value_computed: {r["fair_value"]}\n'
          f'rating_computed: {r["rating"]}\nprice_date: 2026-12-18\n---\n')
    (reports / "test" / "fundamental_analysis_2026-12-20_openai.md").write_text(fm, encoding="utf-8")
    # A -2 duplicate written later must not be the one compared.
    (reports / "test" / "fundamental_analysis_2026-12-20_openai-2.md").write_text("---\n---\n")
    monkeypatch.setattr(vs, "REPORTS", reports)
    assert vs.check(tmp_path / "s.csv") == 0
    (reports / "test" / "fundamental_analysis_2026-12-20_openai.md").write_text(
        fm.replace(f"rating_computed: {r['rating']}", "rating_computed: 賣出"), encoding="utf-8")
    assert vs.check(tmp_path / "s.csv") == 1
