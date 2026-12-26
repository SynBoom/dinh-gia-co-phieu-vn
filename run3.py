"""Offline entry point. Never reads API keys, never instantiates Live."""

import json
import socket
import unittest
from unittest.mock import patch

import analyst as ai
import run
from contract import ROOT, packet

OUT = ROOT / "results"


def save(name, obj):
    (OUT / name).write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )


def run_checks():
    run.main()
    import test_gate3

    with (OUT / "tests_gate3.txt").open("w", encoding="utf8") as log:
        suite = unittest.defaultTestLoader.loadTestsFromModule(test_gate3)
        tests = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    if tests.testsRun == 0 or not tests.wasSuccessful():
        raise SystemExit("Cổng 3 FAIL")
    events = json.loads((ROOT / "replay/events.json").read_bytes())
    data = json.loads((OUT / "detail.json").read_bytes())
    qs = {r["symbol"]: r for r in data["results"]}
    runs = {}
    for s, q in qs.items():
        result = ai.review(q, events, ai.Replay())
        if result["mode"] != ("quant_only" if s == "PNJ" else "reviewed"):
            raise SystemExit("Replay FAIL " + s)
        runs[s] = result
        if result["mode"] == "reviewed":
            save("request_" + s + ".json", packet(q, events))
    malformed = ai.Replay().fixture("HPG")
    a = ai.parse(malformed["choices"][0]["message"]["content"])
    a["warning"]["observed"] = 99999
    malformed["choices"][0]["message"]["content"] = json.dumps(a)
    failures: dict[str, list[object]] = {
        "OFFLINE": [OSError("offline")],
        "429_ACCOUNT": [ai.HTTP(429, remaining="0")],
        "429_ALL": [ai.HTTP(429)] * len(ai.ROUTES),
        "QUOTA": [ai.HTTP(402)],
        "ROTATE": [ai.HTTP(429, retry_after="8"), "valid"],
        "FABRICATED": [("reply", malformed)] * len(ai.ROUTES),
        "BAD_JSON": [b"{"] * len(ai.ROUTES),
    }
    for tag, errors in failures.items():
        r = ai.review(qs["HPG"], events, ai.Mock(errors))
        if r["mode"] != ("reviewed" if tag == "ROTATE" else "quant_only"):
            raise SystemExit("Fallback FAIL " + tag)
        runs[tag] = r
    lines = [
        "THẨM ĐỊNH CỔNG 3 | HOSE V1 | 22/12/2026",
        "Cổng 2 PASS có điều kiện. Cổng 3 PASS. Bản này chỉ kiểm thử ngoại tuyến.",
        f"Cổng 3 đạt {tests.testsRun}/{tests.testsRun} ca Mock và Replay.",
        "Không gọi API AI. Chi phí thực tế của lượt chạy offline bằng 0 đồng.",
        "Các phản hồi mô hình được dựng sẵn. Chưa kiểm chứng chất lượng hoặc hạn mức API thật.",
        "",
        "1. CỔNG 2 SAU HIỆU CHỈNH",
        "48 ca ban đầu và 5 ca bổ sung đều đạt. ZIP Windows giữ nguyên SHA-256.",
        "Cả hai chiều dùng cash_dcf. Với tỷ lệ tái đầu tư cố định, tăng trưởng dòng tiền",
        "chuẩn hóa bằng tăng trưởng lợi nhuận nền. Nghiệm g trên ba mã không đổi.",
        "Dùng FY2025 do chưa có đủ căn cứ TTM. Cả ba mã đều có cờ đỏ ở độ trễ 356 ngày.",
        "🔴 Độ trễ BCTC > 6 tháng so với ngày giá",
        "Mã   Dòng tiền     Gốc chuẩn hóa (tỷ đồng)    g hàm ý     Sai số khớp vốn hóa (đồng)",
    ]
    for s, q in qs.items():
        lines.append(
            f"{s}     {q['reverse_variable']}         {q['core_cash0'] / 1e9:>12,.2f}           {q['implied_growth']:>8.2%}          {q['reverse_error_vnd']:>10.4f}"
        )
    lines += [
        "",
        "2. ĐỐI CHIẾU PHẢN HỒI VÀ CHẾ ĐỘ DỰ PHÒNG",
        "Tên ca             Chế độ         Số lượt giả lập   Lý do",
    ]
    for tag, r in runs.items():
        q = r.pop("quant")
        original = qs[q["symbol"]]
        if ai.encode(q) != ai.encode(original) or r["cost_usd"] != 0 or r["network_requests"] != 0:
            raise SystemExit("INVARIANT FAIL")
        r["quant_identical"] = True
        lines.append(
            f"{tag:<18} {r['mode']:<18} {len(r['attempts'])}            {r['reason'] or 'Hợp lệ'}"
        )
    save("audit_gate3.json", runs)
    lines += [
        "Luồng 1 giữ nguyên từng byte JSON chuẩn hóa trong mọi ca trên.",
        "429 riêng một tuyến có thể đổi model. 429 toàn tài khoản hoặc hết quota dừng ngay.",
        "Khi mọi tuyến lỗi, không dùng phản hồi sai và không làm mất bảng định giá.",
        "FABRICATED và BAD_JSON ghi lỗi chi tiết từng tuyến trong audit_gate3.json.",
        "",
        "3. MẪU PHẢN BIỆN ĐƯỢC DỰNG SẴN ĐỂ TÁI PHÁT",
        "Phạm vi chỉ gồm sự kiện mới nhất trong danh sách nguồn đã nạp cho từng mã.",
        "Khoảng thử do cấu hình quy định. Nguồn tin chỉ chứng minh sự kiện.",
        "Không tự áp dụng gợi ý. 100 điểm cơ bản tương ứng một điểm phần trăm.",
    ]
    for s in ("HPG", "MWG"):
        c = runs[s]["critique"]
        e = c["event"]
        lines += [
            "",
            s + " | " + e["published"],
            e["summary"],
            e["impact"],
            e["url"],
            c["warning"]["text"],
            str(c["warning"]["evidence"]["ref"]),
        ]
        for name in ("growth", "margin"):
            z = c[name]
            lo, hi = z["sensitivity_bp"]
            label = "Giữ nguyên" if lo == hi == 0 else f"Thử từ {lo:+d} đến {hi:+d} điểm cơ bản"
            lines.append(f"{z['variable']} — {label}. Đối chiếu {z['evidence']['ref']}.")
    lines += [
        "",
        "PNJ không có tin hợp lệ trong mẫu. Chỉ trả kết quả định lượng kèm cờ đỏ.",
        "",
        "4. GIỚI HẠN NGHIỆM THU",
        "Mô hình chỉ chọn mã cảnh báo, sự kiện và hướng thử đã được giới hạn.",
        "Python ghép tóm tắt nguồn, chỉ số và khoảng thử. Không chấp nhận câu tự do",
        "hay số do AI viết. Hệ thống không xác minh độc lập tính đúng của tin đầu vào.",
        "Lệnh này chỉ phát lại tin mẫu Cổng 3. Không kết luận model thật còn hoạt động,",
        "có khả năng lập luận tốt hay sẽ luôn miễn phí. Kết quả ứng dụng xem báo cáo Cổng 4.",
        "Các khoảng thử chỉ để phân tích độ nhạy.",
    ]
    (OUT / "Bao_cao_Cong_3.txt").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    print("Gate 3 OFFLINE PASS", tests.testsRun, "| results/Bao_cao_Cong_3.txt")


if __name__ == "__main__":
    with patch.object(
        socket.socket, "connect", side_effect=AssertionError("offline only")
    ) as guard:
        run_checks()
        guard.assert_not_called()
