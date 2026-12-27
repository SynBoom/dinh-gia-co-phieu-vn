"""Release gates for V1 calculations, reserved V2 sectors and live YAML rendering."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
import yaml
from streamlit.testing.v1 import AppTest

from engines.registry import ENGINES
from normalizer import Block, Frozen, annual
from sector_policy import reserved
from test_access import sign_in
from valuation import CASES, inputs, value

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "sector_playbooks.yaml"
BOOKS = yaml.safe_load(CONFIG.read_text(encoding="utf8"))


@pytest.mark.parametrize(
    ("symbol", "method"), [("HPG", "FCFF"), ("VNM", "FCFF"), ("MWG", "FCFE"), ("PNJ", "FCFE")]
)
def test_bridge_and_discount(symbol: str, method: str) -> None:
    db = Frozen()
    bs = annual(db, symbol, "BS", 2025)

    for field, delta in (("bsa2", 11111), ("bsa56", 22222), ("bsa71", 33333), ("bsa210", 44444)):
        bs[field] += delta
    bridge = (
        bs["bsa2"] + bs["bsa5"] - (bs["bsa56"] + bs["bsa71"]) - bs["bsa210"]
        if method == "FCFF"
        else 0
    )
    base = value(db, symbol)
    assert base["method"] == method and base["bridge"] == bridge
    for rate in ("wacc", "ke"):
        cases = [replace(c, **{rate: getattr(c, rate) + 0.01}) for c in CASES]
        updated = value(db, symbol, cases)
        for row, old, c in zip(updated["scenarios"], base["scenarios"], cases, strict=True):
            expected = c.wacc if method == "FCFF" else c.ke
            assert row["rate"] == expected
            assert row["equity"] == row["pv"] + bridge
            assert row["per_share"] == row["equity"] / updated["shares"]
            assert row["years"][0]["pv"] == pytest.approx(row["years"][0]["cash"] / (1 + expected))
            if (rate == "wacc") == (method == "FCFF"):
                assert row["pv"] < old["pv"]
            else:
                assert row["pv"] == old["pv"]


def test_bank_contract() -> None:
    rule = BOOKS["BANK"]
    assert rule["enabled"] and set(rule["methods"]) == {"RI", "DDM"}
    assert rule["discount"] == "Ke" and set(rule["required"]) == {"ROE", "P/B"}
    assert {"FCFF", "FCFE", "EBITDA"} <= set(rule["forbidden"])


def test_real_estate_contract() -> None:
    rule = BOOKS["REAL_ESTATE"]
    assert rule["enabled"] and set(rule["methods"]) == {"RNAV", "P/B"}
    assert rule["default_basis"] == "book_pb_roe" and rule["land_delta_billion"] == 0
    assert {"RNAV", "P/B", "leverage", "ROE", "bsa15", "short_term_advances", "CFO"} <= set(
        rule["required"]
    )
    assert {"FCFF", "FCFE", "DCF_5Y"} <= set(rule["forbidden"])


@pytest.mark.parametrize(
    ("sym", "icb", "group"),
    [
        ("VCB", "", "BANK"),
        ("MBB", "", "BANK"),
        ("KDH", "", "REAL_ESTATE"),
        ("NLG", "", "REAL_ESTATE"),
        ("XYZ", "8355", "BANK"),
        ("XYZ", "8633", "REAL_ESTATE"),
    ],
)
def test_no_dcf_or_ebitda(sym: str, icb: str, group: str) -> None:
    assert reserved(sym, icb) == group
    assert set(ENGINES) == {"FCFF", "FCFE"}
    for method, engine in ENGINES.items():
        db = SimpleNamespace(symbol=sym, book=method, info={"icb": icb})
        with (
            patch("engines.dcf.inputs", side_effect=AssertionError("V1 metrics forbidden")),
            patch("engines.dcf.cash_dcf", side_effect=AssertionError("DCF forbidden")),
        ):
            with pytest.raises(Block, match="SKIP"):
                value(db, sym)
            with pytest.raises(Block, match="SKIP"):
                engine(db, sym, CASES, None, 0.0)
            with pytest.raises(Block, match="SKIP"):
                inputs(db, sym)


@pytest.mark.parametrize(
    ("sym", "key", "names"),
    [
        ("HPG", "FCFF", "Graham / Buffett / Damodaran"),
        ("MWG", "FCFE", "Lynch / Fisher / Buffett"),
        ("VCB", "BANK", "Damodaran"),
        ("MBB", "BANK", "Damodaran"),
        ("NLG", "REAL_ESTATE", "Graham / Klarman"),
        ("KDH", "REAL_ESTATE", "Graham / Klarman"),
    ],
)
def test_heading_reads_yaml(
    sym: str, key: str, names: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOSE_DB", str(tmp_path / "sandbox.sqlite3"))
    monkeypatch.setenv("HOSE_OFFLINE_TEST", "1")
    with patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")):
        app = sign_in(AppTest.from_file(str(ROOT / "app.py"), default_timeout=35).run())
        app.text_input(key="ticker").input(sym)
        next(b for b in app.button if b.label == "Mở định giá").click().run()

        def title() -> str:
            assert not app.exception
            return str(next(m.value for m in app.markdown if 'class="philosophy"' in m.value))

        html = title()
        assert (
            html.index('class="co"')
            < html.index(sym)
            < html.index('class="philosophy"')
            < html.index(names)
            < html.index(BOOKS[key]["focus"])
        )
        if key in {"BANK", "REAL_ESTATE"}:
            assert "V2 chưa mở" not in html
            assert {
                "Chi phí vốn chủ Ke (%)",
                "ROE kỳ vọng (%)" if key == "BANK" else "ROE mục tiêu (%)",
            } <= {x.label for x in app.slider}
            captions = [v.value for v in app.caption]
            assert (BOOKS["REAL_ESTATE"]["guide"]["help"] in captions) == (key == "REAL_ESTATE")
            locked = sym in ("MBB", "KDH")
            assert (BOOKS["guidance"]["shares"]["help"] in captions) == locked
            assert any(b.label == "Lưu phân tích" for b in app.button) != locked
            assert not any("Tạm khóa" in v.value for v in app.error)
        original = Path.read_text
        sample = yaml.safe_load(original(CONFIG, encoding="utf8"))
        sample[key].update(investors=["TEST-A", "TEST-B"], focus="SENTINEL-FOCUS")

        def changed(path: Path, *args: Any, **kwargs: Any) -> str:
            if path.resolve() == CONFIG:
                return yaml.safe_dump(sample)
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", changed):
            app.run()
            new = title()
            assert "TEST-A / TEST-B" in new and "SENTINEL-FOCUS" in new and names not in new


@pytest.mark.parametrize(
    ("key", "names", "models"),
    [
        ("FCFF", ["Graham", "Buffett", "Damodaran"], ["FCFF"]),
        ("FCFE", ["Lynch", "Fisher", "Buffett"], ["FCFE"]),
        ("BANK", ["Damodaran"], ["RI", "DDM", "P/B"]),
        ("REAL_ESTATE", ["Graham", "Klarman"], ["P/B", "RNAV"]),
    ],
)
def test_all_books(key: str, names: list[str], models: list[str]) -> None:
    rule = BOOKS[key]
    assert rule["investors"] == names and rule["name"].strip()
    assert all(m in " ".join(rule["models"]) for m in models)
    assert len(rule["focus"].split()) >= 8 and not rule["focus"].isascii()
    if key != "REAL_ESTATE":
        assert rule["discount"] == ("WACC" if key == "FCFF" else "Ke")


@pytest.mark.parametrize("symbol", ["VCB", "MBB"])
@pytest.mark.parametrize("ke", [0.10, 0.14])
def test_parent_only(symbol: str, ke: float) -> None:
    from engines.bank_ri import bank
    from v2_replay import frozen

    data = frozen(symbol)
    a = data.annual
    book = a.closing.total - a.closing.nci
    roe = a.income * 2 / (book + a.opening.total - a.opening.nci)
    result = bank(data, ke, 0.02)
    assert result.rate == ke and result.parent_book == book
    assert result.roe == pytest.approx(roe)
    assert result.ri == pytest.approx(book + (roe - ke) * book / (ke - 0.02))
    assert result.ddm == pytest.approx((roe - 0.02) * book / (ke - 0.02))
    assert result.pb == pytest.approx(result.ri / book)
    if symbol == "VCB":
        assert result.bvps == pytest.approx(224516229000000 / 8355675094)
        assert result.ri_per_share == pytest.approx(result.ri / 8355675094)
    else:
        assert (
            result.bvps
            is result.ri_per_share
            is result.ddm_per_share
            is result.pb_per_share
            is None
        )
        assert "MANUAL_SHARES" in result.warning


@pytest.mark.parametrize("symbol", ["KDH", "NLG"])
@pytest.mark.parametrize("delta", [-100.25, 0, 310.75])
def test_net_land_once(symbol: str, delta: float) -> None:
    from engines.realestate_rnav import property_value
    from v2_replay import frozen

    data = frozen(symbol)
    m = data.metrics
    assert m
    baseline = property_value(data, 0.12, 0.02)
    r = property_value(data, 0.12, 0.02, delta)
    assert (
        baseline.equity
        == baseline.base
        == pytest.approx(baseline.parent_book * (baseline.roe - 0.02) / 0.10)
    )
    assert r.base == baseline.base and r.equity == pytest.approx(baseline.equity + delta * 1e9)
    assert r.cfo == m.cfo < 0 and r.advances == m.advances
    assert r.inventory_ratio == m.inventory / m.assets
    assert r.debt_to_equity == (m.short_debt + m.long_debt) / data.annual.closing.total
    assert (
        property_value(replace(data, metrics=replace(m, inventory=0)), 0.12, 0.02, delta).equity
        == r.equity
    )
    if symbol == "KDH":
        assert r.per_share is None and "MANUAL_SHARES" in r.warning
    else:
        assert r.per_share == pytest.approx(r.equity / 485097383)


def test_v2_dependencies() -> None:
    import ast

    from engines.v2_registry import OFFLINE_ENGINES
    from v2_replay import frozen

    assert set(OFFLINE_ENGINES) == {"BANK", "REAL_ESTATE"}
    for name in ("v2_common", "bank_ri", "realestate_rnav", "v2_registry"):
        tree = ast.parse((ROOT / "engines" / (name + ".py")).read_text(encoding="utf8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom, ast.Call, ast.Name, ast.Attribute)):
                text = ast.unparse(node).lower()
                assert not any(
                    token in text
                    for token in (
                        "ebitda",
                        "fcff",
                        "fcfe",
                        "engines.dcf",
                        "valuation",
                        "engines.registry",
                        "engines.financials",
                    )
                )
    with (
        patch("engines.dcf.cash_dcf", side_effect=AssertionError),
        patch("engines.dcf.inputs", side_effect=AssertionError),
    ):
        for key, symbol in (("BANK", "VCB"), ("REAL_ESTATE", "NLG")):
            assert OFFLINE_ENGINES[key](frozen(symbol), 0.12, 0.02)


def test_v3_broker_cycle() -> None:
    from engines.v3_registry import evaluate
    from v3_replay import sample

    c = sample("SSI")
    r = evaluate(c)
    assert r.metrics["ROE_5Y"] == pytest.approx(0.13364459499880174)
    assert r.metrics["parent"] == 39121793779416
    assert r.values["RI"] == pytest.approx(r.values["PB"])
    assert set(r.values) == {"PB", "RI"} and "FY_GAP_isa22" in r.warnings
    assert evaluate(replace(c, plan=replace(c.plan, next_dividend=None, wacc=None))) == r
    c.db.get("BS", 2020).pop("bsa210")
    with pytest.raises(Block):
        evaluate(c)


def test_v3_insurer() -> None:
    from engines.v3_registry import evaluate
    from v3_replay import sample

    c = sample("BVH")
    r = evaluate(c)
    assert r.values["DDM"] == pytest.approx(600e9 / 0.09)
    assert set(r.values) == {"DDM", "PB"} and r.method == "DDM"
    assert r.metrics["parent"] == 26247227904442
    assert r.metrics["isi105"] != r.metrics["isi64"]
    c.db.get("BS", 2026, 3).pop("bsa70")
    assert evaluate(c) == r
    with pytest.raises(Block):
        evaluate(replace(c, plan=replace(c.plan, next_dividend=None)))


@pytest.mark.parametrize("s", ["REE", "GMD", "CTD", "FPT"])
def test_v3_operating(s: str) -> None:
    from engines.v3_registry import evaluate
    from v3_replay import sample

    c = sample(s)
    r = evaluate(c)
    with pytest.raises(Block):
        evaluate(replace(c, plan=replace(c.plan, wacc=c.plan.terminal)))
    assert r.values["FCFF"] == pytest.approx(
        evaluate(replace(c, plan=replace(c.plan, ke=0.15))).values["FCFF"]
    )
    if s in ("REE", "GMD"):
        assert r.metrics["years"] == 10 and "DDM" in r.values
        assert (
            "MISSING_D1" in evaluate(replace(c, plan=replace(c.plan, next_dividend=None))).warnings
        )
    if s == "FPT":
        assert "FCFE" in r.values
        assert (
            r.values["FCFE"] == evaluate(replace(c, plan=replace(c.plan, wacc=0.15))).values["FCFE"]
        )
    if s == "CTD":
        assert "HIGH_RECEIVABLES" in r.warnings
        assert r.metrics["receivables_assets"] == pytest.approx(16041296867342 / 41026251270957)
        assert r.metrics["CFO_NET"] == pytest.approx(1.1169887858447018)
        assert (
            "LOW_CASH_CONVERSION"
            in evaluate(replace(c, plan=replace(c.plan, conversion_floor=1.2))).warnings
        )
        c.db.get("BS", 2026, 3).pop("bsa9")
        with pytest.raises(Block):
            evaluate(c)


def test_v3_no_cross_sector() -> None:
    from engines.v3_registry import PLUGINS
    from v3_replay import sample

    for name, plugin in PLUGINS.items():
        with pytest.raises(Block, match="WRONG_PLUGIN"):
            plugin(sample("SSI" if name != "BROKER" else "BVH"))


@pytest.mark.parametrize("symbol", ["PVS", "SHS", "IDC", "NVB", "CEO"])
def test_cross_exchange(symbol: str) -> None:
    from datetime import date

    from company_profile import quotes
    from normalizer import raw
    from risk import adjusted

    d = date(2026, 12, 23)
    r = dict(
        code=symbol,
        date=str(d),
        floor="HNX",
        type="STOCK",
        nmVolume=200,
        close=25.3,
        high=26,
        low=24,
        adClose=25.25,
    )
    c = dict(Symbol=symbol, Ngay="23/12/2026", GiaDongCua=25.3, GiaCaoNhat=26, GiaThapNhat=24)
    info = dict(floor="HOSE")
    a, b, days = quotes(
        dict(info=info, price=dict(data=[r]), cafe={"Data": {"Data": [c]}}), symbol, d
    )
    db = SimpleNamespace(
        info=info,
        asof=d,
        field_sources={},
        files={symbol + "_price.json": a, symbol + "_cafe.json": b},
    )
    assert raw(db, symbol, days[0]) == 25300
    assert adjusted(
        SimpleNamespace(demo=True, floor="HOSE"), symbol, [r], d, d, lambda *_: None
    ) == {d: 25.25}
    for key, v in [
        ("Ngay", "22/12/2026"),
        ("Symbol", "ABC"),
        ("GiaDongCua", 25),
        ("GiaCaoNhat", 24),
    ]:
        with patch.dict(c, {key: v}), pytest.raises(Block):
            raw(db, symbol, days[0])


@pytest.mark.parametrize(
    ("payout", "official"), [(0.56, False), (4.82, False), (19.99, False), (20, True)]
)
def test_pvd_reference(payout: float, official: bool) -> None:
    from ui.audit_trail import steps
    from ui.comparison import value as base_price
    from ui.new_sectors import FIELDS, one
    from v3_replay import sample

    c = sample("REE")
    db = SimpleNamespace(
        symbol="PVD",
        info={"floor": "HOSE"},
        fy=2025,
        book="INFRA",
        asof=c.db.day,
        decision=c.decision,
        resolved=c.decision.shares,
        latest_quarter=(2026, 3),
        payout_history={2023: 20, 2024: 25, 2025: 30},
    )
    params = {FIELDS[k][0]: v for k, v in dict(ke=11, t=3, payout=payout, g=4, w=9, tax=20).items()}
    with (
        patch("ui.new_sectors.reports_for", return_value=c.db),
        patch("ui.new_sectors.evaluate", side_effect=Block("CASH_DOMAIN")),
    ):
        row = one(db, params, "TTM", 14950)
        assert row["models"]["DDM"] > 0 and (base_price(row) is not None) == official
        assert "đ/cp" in steps(row)[-1]
        db.payout_history = {2025: 40}
        assert base_price(one(db, params, "TTM", 14950)) is None


def test_plant_deposits() -> None:
    from engines.financials import select_basis
    from normalizer import D
    from ui.audit_trail import steps

    db = Frozen()
    t = select_basis(
        SimpleNamespace(
            files=db.files, fy=2025, latest_quarter=(2026, 3), book="FCFF", symbol="HPG", asof=D
        ),
        "TTM",
    )
    q = value(t, "HPG")
    m = q["metrics"]
    assert m["bsa5"] == 39273855125563
    with patch.dict(t.ttm_rows[2], bsa5=m["bsa5"] + 1000000):
        other = value(t, "HPG")
    assert other["bridge"] - q["bridge"] == 1000000
    assert other["metrics"]["invested_capital_avg"] == m["invested_capital_avg"] - 500000
    assert "bsa5" in str(steps(q))


def test_holding_floor() -> None:
    from engines.holding import holding
    from test_formal import coverage_case

    c = coverage_case("VIC")
    plan = replace(c.plan, ke=0.1406, pb_history=(1.5, 2.0, 2.6, 3.0, 5.0))
    result = holding(replace(c, plan=plan))
    assert result.metrics["PB_ROE"] < 0.3 and result.metrics["PB"] == 2.6
    for delta in [-10, 10, 501.65, 200000]:
        manual = holding(replace(c, plan=replace(plan, sotp_billion=delta)))
        assert manual.values["PB"] == result.values["PB"]
        assert manual.metrics["PB_5Y"] == result.metrics["PB_5Y"]
        assert manual.values["SOTP"] == result.values["SOTP"] + delta * 1e9


@pytest.mark.parametrize("delta", [0.01, 501.65, 200000.0])
@pytest.mark.parametrize(
    "history",
    [
        (),
        (0.05, 0.06, 0.07, 0.08, 0.09),
        (
            4.29091001949658,
            2.6067656958488863,
            1.8030419831194087,
            1.2548643992607822,
            2.5971863839549814,
        ),
    ],
)
def test_sotp_increases_per_share(delta: float, history: tuple[float, ...]) -> None:
    from engines.holding import holding
    from test_formal import coverage_case

    c = coverage_case("VIC")
    plan = replace(c.plan, ke=0.1406, terminal=0.0275, pb_history=history)
    before = holding(replace(c, plan=plan))
    after = holding(replace(c, plan=replace(plan, sotp_billion=delta)))
    assert before.per_share and after.per_share and c.decision.shares
    baseline = before.per_share["SOTP"]
    adjusted = after.per_share["SOTP"]
    assert adjusted > baseline
    assert adjusted - baseline == pytest.approx(delta * 1e9 / c.decision.shares, abs=1e-9)
    if history and min(history) > 1:
        assert round(baseline) == 64628
        if delta == 501.65:
            assert round(adjusted) == 64692
        if delta == 200000:
            assert round(adjusted) == 90394


def test_scope_change() -> None:
    from v3_replay import sample

    c = sample("FPT")
    assert c.db.scope_break(c.end)
    assert not replace(c.db, annual_basis=True).scope_break(c.end)


def test_auth_marker() -> None:
    import secrets

    from auth import device_marker, fingerprint
    from device_cookie import issue, valid

    password_hash = fingerprint(secrets.token_urlsafe())
    token = issue(password_hash)
    marker = device_marker(token)
    assert marker == device_marker(issue(password_hash, token.split(".")[1]))
    assert marker != password_hash.hex() and not valid(marker, password_hash)
    assert not valid(token, fingerprint(secrets.token_urlsafe()))


def test_auth_url_requires_device(monkeypatch: pytest.MonkeyPatch) -> None:
    import secrets

    import auth
    from device_cookie import issue

    password = secrets.token_urlsafe()
    monkeypatch.setattr(auth, "password", lambda: password)
    token = issue(auth.fingerprint(password))
    marker = auth.device_marker(token)

    def open_app(saved: str) -> AppTest:
        with patch("device_cookie.restore_device", return_value=saved):
            app = AppTest.from_string(
                "from auth import require_login\nimport streamlit as st\nrequire_login()\nst.success('OK')",
                default_timeout=15,
            )
            app.query_params["auth"] = marker
            return app.run()

    first = open_app(token)
    assert not first.exception and first.success and first.query_params["auth"] == marker
    assert open_app(token).success
    assert not open_app("").success
    monkeypatch.setattr(auth, "password", secrets.token_urlsafe)
    assert not open_app(token).success


def test_pb_year_validation() -> None:
    import json
    from datetime import date

    from sector_rates import historical_pb

    rows = [
        dict(code="VIC", ratioCode="PRICE_TO_BOOK", reportDate=str(date(y, m, d)), value=y - 2019)
        for y in range(2021, 2026)
        for m in range(1, 13)
        for d in range(1, 16)
    ]
    feed = SimpleNamespace(get=lambda *_: json.dumps(dict(data=rows)))
    db = SimpleNamespace(symbol="VIC", asof=date(2026, 12, 25), fy=2025)
    assert historical_pb(feed, db) == {y: y - 2019 for y in range(2021, 2026)}
    rows.append(rows[0])
    with pytest.raises(Block):
        historical_pb(feed, db)
    del rows[:180]
    with pytest.raises(Block):
        historical_pb(feed, db)
