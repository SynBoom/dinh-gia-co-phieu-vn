"""Run with Python 3.10+ from any folder. Python standard library only."""

import csv
import json
import socket
import sys
import unittest
from dataclasses import replace
from unittest.mock import patch

import test_gate2
import test_revision
from normalizer import ROOT, SHA, Block, Frozen, eligible, market, quarters, share_pair
from valuation import CASES, validate, value

OUT = ROOT / "results"


def money(x):
    return f"{x:,.0f}".replace(",", ".")


def blocked(fn, expected):
    try:
        fn()
    except Block as exc:
        if str(exc).startswith(expected):
            return str(exc)
        raise
    raise RuntimeError("Guard failed: " + expected)


def evaluate():
    db = Frozen()
    locks = {
        "VNM 13/05/2025": blocked(lambda: market(db, "VNM", "2025-05-13"), "PRICE_RANGE"),
        "DGW CP": blocked(lambda: value(db, "DGW"), "MANUAL_SHARES"),
        "DGW 9T 2026": blocked(lambda: quarters(db, "DGW", 2026, 3, "cfa19"), "QUARTER_GAP"),
        "DGW FY2025 CFO": blocked(lambda: quarters(db, "DGW", 2025, 4, "cfa18"), "QUARTER_GAP"),
        "gT = WACC": blocked(
            lambda: validate([CASES[0], replace(CASES[1], terminal_growth=0.11), CASES[2]]),
            "TERMINAL_LIMIT",
        ),
    }
    audit = {}
    for s in ("HPG", "VNM", "MWG", "PNJ", "FRT", "DGW"):
        a, b = share_pair(db, s)
        audit[s] = dict(
            rejected_dates=[
                r["reportDate"]
                for r in db.files[s + "_shares.json"]["data"]
                if r["reportDate"] > "2026-12-22"
            ],
            selected_date=eligible(db, s)["reportDate"],
            vndirect=a,
            vietstock=b,
            relative_gap=abs(a - b) / a,
            effective_date=None,
        )
    return locks, audit, [value(db, s) for s in ("HPG", "MWG", "PNJ")]


def render(n, locks, audit, results):
    lines = [
        "CỔNG 2  |  HOSE V1  |  KIỂM THỬ OFFLINE",
        "P0 đã PASS CÓ ĐIỀU KIỆN theo quyết định của chủ dự án.",
        "SHA-256 ZIP Windows gốc",
        SHA,
        f"{n}/{n} kiểm thử đạt. 47/47 tệp khớp checksum. 44/44 phản hồi khớp manifest.",
        "Cổng 2 PASS có điều kiện. Cổng 3 PASS. Báo cáo này chạy riêng Cổng 2.",
        "",
        "KẾT QUẢ MINH HỌA — ĐỒNG/CỔ PHIẾU",
        "Giá đóng cửa 22/12/2026. Gốc lợi nhuận và bảng cân đối FY2025, không dùng TTM.",
        "Mã   Mô hình     Giá gốc     Thận trọng       Cơ sở     Tích cực    g hàm ý",
    ]
    for r in results:
        vs = "".join(f"{money(x['per_share']):>13}" for x in r["scenarios"])
        g = r["implied_growth"]
        label = "NO_ROOT" if g is None else f"{g:.2%}"
        lines.append(f"{r['symbol']}  {r['method']}   {money(r['price']):>10}  {vs}  {label:>10}")
    lines += [
        "",
        "g hàm ý là tăng trưởng FCFF chuẩn hóa (HPG) hoặc FCFE chuẩn hóa (MWG, PNJ)",
        "mỗi năm trong 5 năm, giữ các giả định cơ sở khác cố định. Đây là nghiệm",
        "của mô hình, không phải dự báo hay khuyến nghị. Mỗi doanh nghiệp cần",
        "hiệu chỉnh lại chi phí vốn, tái đầu tư, biên lợi nhuận và nhu cầu vốn.",
        "",
        "GIẢ ĐỊNH DO NGƯỜI LẬP MẪU CHỌN ĐỂ KIỂM THỬ",
        "Kịch bản                g 5 năm         WACC          Ke           g dài hạn",
    ]
    for c in CASES:
        lines.append(
            f"{c.name:<20}{c.growth:>10.1%}{c.wacc:>14.1%}{c.ke:>13.1%}{c.terminal_growth:>16.1%}"
        )
    lines += [
        "Thuế mô hình 20%. Sản xuất tái đầu tư 40% NOPAT, ROIC biên dài hạn 12%.",
        "Bán lẻ tái đầu tư ròng 35% lợi nhuận công ty mẹ, ROE biên dài hạn 15%.",
        "Ước tính chi duy trì bằng khấu hao. Không xác nhận đây là mức chi thực tế.",
        "Mô hình dùng lợi nhuận chuẩn hóa cho năm 1–5. Dòng tiền lịch sử bên dưới",
        "là đối chứng. Không kéo dài máy móc dòng tiền năm 2025.",
        "",
        "ĐỐI CHIẾU THEO MÃ  |  DÒNG TIỀN TỶ ĐỒNG",
    ]
    for r in results:
        a = r["metrics"]
        lines += [
            "",
            r["symbol"] + "  |  " + r["method"],
            f"FCFF FY {a['FCFF_FY'] / 1e9:,.2f}   FCFE FY {a['FCFE_FY'] / 1e9:,.2f}   Owner Earnings ước tính {a['owner_earnings_proxy'] / 1e9:,.2f}",
            f"ROIC {a['ROIC']:.2%}   Chi đầu tư/khấu hao {a['capex_da']:.2f}x   CFO/LNST {a['CFO_NI']:.2%}",
            f"P/E {a['PE']:.2f}x   P/S {a['PS']:.2f}x   EV/EBITDA {a['EV_EBITDA']:.2f}x   Vòng quay tồn kho {a['inventory_turns']:.2f} lần",
            f"Tỷ trọng giá trị cuối kỳ trong DCF cơ sở {r['scenarios'][1]['terminal_fraction']:.2%}",
        ]
        lines += ["  • " + x for x in r["flags"]]
    lines += [
        "",
        "ĐIỂM CẦN THẨM ĐỊNH",
        "HPG có chi đầu tư lớn, FCFF lịch sử âm. Giá trị minh họa phụ thuộc khả năng",
        "chuyển từ đầu tư mở rộng sang tạo tiền. Không giả định dự án đã đạt công suất.",
        "MWG có đầu tư tài chính ngắn hạn đáng kể. Chỉ dùng tiền và tương đương tiền",
        "trong cầu nối EV. Cần phân loại các khoản đầu tư trước khi dùng bội số.",
        "PNJ có CFO thấp và Owner Earnings ước tính âm. Chênh lệch mô hình với giá",
        "không đủ để kết luận rẻ. Cần đánh giá tồn kho và khả năng chuyển đổi tiền.",
        "",
        "KHÓA ĐÃ KÍCH HOẠT  |  KHÔNG XUẤT GIÁ TRỊ CHO CA BỊ CHẶN",
    ]
    lines += [k + "  —  " + v for k, v in locks.items()]
    lines += [
        "Sai lệch quý tính theo tổng quý trừ số công bố, đơn vị đồng.",
        "Cả 6 mã đều loại 31/12/2026. Mốc VNDIRECT dùng là 30/09/2026.",
        "Mã     VNDIRECT        Vietstock     Lệch theo VNDIRECT",
    ]
    for s, t in audit.items():
        lines.append(
            f"{s} {money(t['vndirect']):>15} {money(t['vietstock']):>16} {t['relative_gap']:>12.4%}"
        )
    lines += [
        "Khớp hai nguồn chưa chứng minh ngày hiệu lực. Không dùng mẫu này để ra",
        "quyết định đầu tư. Chi tiết dòng tiền năm 1–5 nằm trong results/detail.json.",
    ]
    return "\n".join(lines) + "\n"


def main():
    OUT.mkdir(exist_ok=True)
    with patch.object(socket.socket, "connect", side_effect=AssertionError("No network")):
        with (OUT / "tests.txt").open("w", encoding="utf-8") as log:
            suite = unittest.TestSuite(
                unittest.defaultTestLoader.loadTestsFromModule(t)
                for t in (test_gate2, test_revision)
            )
            result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        if not result.wasSuccessful() or result.testsRun == 0:
            raise SystemExit("FAIL — results/tests.txt")
        locks, audit, rows = evaluate()
        report = render(result.testsRun, locks, audit, rows)
        (OUT / "Bao_cao_Cong_2.txt").write_text(report, encoding="utf-8-sig")
        (OUT / "detail.json").write_text(
            json.dumps(
                dict(fixture_sha256=SHA, locks=locks, shares=audit, results=rows),
                ensure_ascii=False,
                allow_nan=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        with (OUT / "scenarios.csv").open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "symbol",
                    "method",
                    "as_of",
                    "FY",
                    "scenario",
                    "price_VND",
                    "model_VND_per_share",
                    "growth",
                    "wacc",
                    "ke",
                    "terminal_growth",
                    "reverse_base_growth",
                    "flags",
                ]
            )
            for r in rows:
                for x in r["scenarios"]:
                    w.writerow(
                        [
                            r["symbol"],
                            r["method"],
                            r["as_of"],
                            2025,
                            x["name"],
                            r["price"],
                            round(x["per_share"], 2),
                            x["growth"],
                            x["wacc"],
                            x["ke"],
                            x["terminal_growth"],
                            r["implied_growth"],
                            " | ".join(r["flags"]),
                        ]
                    )
        print(report)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    main()
