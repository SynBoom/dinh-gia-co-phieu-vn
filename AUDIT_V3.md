# Kiểm toán HOSE V3 ngày 27/12/2026

## Kết quả trên 15 mã

Đã lấy BCTC qua Vietcap, đối chiếu giá VNDIRECT với CafeF và chạy lại giao diện bằng AppTest từ phản hồi lưu trong đợt kiểm tra. Tắt tin và AI khi phát lại. Bốn yêu cầu giá CafeF cho NKG, MWG, BVH và FPT hết thời gian ở lượt đầu, sau đó tải lại thành công. Đợt này thực hiện từ máy kiểm thử, chưa xác minh phiên đăng nhập trên máy chủ Community Cloud của chủ ứng dụng.

Mỗi mã có 5 điểm kiểm tra, mỗi mục một điểm gồm có kỳ quý, có chữ ký, có liên kết TradingView đúng sàn và mã, có nút đặt lại và có thông báo vị thế hoặc lý do khóa. Điểm giao diện không đo độ chính xác dự báo. Hai cột tiền lấy từ bản lưu SQLite tạm với giả định mặc định, đơn vị đồng/cổ phiếu, làm tròn tới đồng. Dấu gạch ngang chỉ kết quả bị khóa. Mẫu bao phủ 7 nhóm và 3 sàn, không đại diện cho mọi mã hay mọi tổ hợp ngành và sàn.

|Mã|Sàn|Nhánh|Ngày giá|BCTC|Kiểm tra /5|TTM đ|FY đ|Trạng thái|
|---|---|---|---|---|---|---|---|---|
|HPG|HOSE|FCFF|2026-12-25|Vietcap|5|23191|12929|FCFF|
|NKG|HOSE|FCFF|2026-12-25|Vietcap|5|-9708|-9037|FCFF|
|MWG|HOSE|FCFE|2026-12-25|Vietcap|5|62719|35717|FCFE|
|VCB|HOSE|BANK|2026-12-25|Vietcap|5|57917|51261|BANK|
|MBB|HOSE|BANK|2026-12-25|Vietcap|5|—|—|Chờ xác nhận|
|NLG|HOSE|REAL_ESTATE|2026-12-25|Vietcap|5|9316|9287|REAL_ESTATE|
|KDH|HOSE|REAL_ESTATE|2026-12-25|Vietcap|5|—|—|Chờ xác nhận|
|SSI|HOSE|BROKER|2026-12-25|Vietcap|5|15088|12317|PB|
|BVH|HOSE|INSURER|2026-12-25|Vietcap|5|26072|21773|DDM|
|REE|HOSE|INFRA|2026-12-25|Vietcap|5|31627|46121|FCFF|
|GMD|HOSE|INFRA|2026-12-25|Vietcap|5|—|—|Chờ xác nhận|
|FPT|HOSE|TECH|2026-12-25|Vietcap|5|21609|46248|FCFF|
|CTD|HOSE|BUILD|2026-12-25|Vietcap|5|22315|—|FCFF|
|PVS|HNX|INFRA|2026-12-23|Vietcap|5|17808|17805|DDM|
|ACV|UPCOM|INFRA|2026-12-25|Vietcap|5|—|—|Khóa|

- 11 mã ghi được kết quả TTM, 10 mã có cả FY. NKG có giá trị vốn chủ âm theo mô hình, thẻ giao diện giữ sàn 0 đồng. CTD chỉ dùng các kỳ kết thúc tháng 6 cho thống kê năm, đủ 3/5 kỳ biên EBIT. Không dùng năm lịch để thay FY kiểm toán. Khi không có cặp FCFF dương liên tiếp, thanh tăng trưởng ghi rõ mốc dự phòng 5%.
- PVS dùng giá khớp gần nhất ngày 23/12. Hai phiên sau không khớp lệnh. FCFF không dương nên số TTM chỉ là minh họa DDM. ACV có giá khớp 33.300 đ, FCFF không dương và tỷ lệ chi trả ước tính rất nhỏ, làm tròn về 0,00%. Không suy ra giá trị nội tại bằng 0 hay tạo cổ tức thay thế.
- CafeF trả n/a tại KlcpLuuHanh cho MBB, KDH và GMD. Các cặp VNDIRECT và Vietstock lần lượt là 10.068.749.885 và 10.268.630.600, 1.122.214.899 và 1.245.297.704, 432.892.509 và 649.337.392. Chưa đủ hai nguồn đồng thuận, phải chờ làm mới. Nhập tay chỉ mở khi có đủ ba nguồn xung đột. GMD trong mẫu đóng băng có đủ hai nguồn đồng thuận.
- Khi giá đóng cửa khác đơn vị đúng 1.000 lần, vẫn kiểm tra mã, ngày, khoảng giá riêng, giá trị khớp chia khối lượng và giá bình quân. Không chấp nhận tỷ lệ gần 1.000. MCH đang thuộc HOSE theo danh mục thu thập. Các ca chênh đơn vị là kiểm thử mô phỏng, không phải kết luận rằng cả ba mã đều gặp lỗi này ở phiên vừa kiểm tra.
- Chuỗi Vietcap → VNDIRECT → CafeF đã có trước đợt này. Kiểm tra lại đường chuyển nguồn bằng lỗi giả lập và phản hồi đóng băng. Cơ chế này dành cho BCTC, không thay thế kiểm tra giá hay cổ phiếu. Nếu không đủ dữ liệu, ứng dụng vẫn khóa.

## Kiểm tra hai phát hiện

### A · Có rủi ro chặn nhầm ở công ty chứng khoán

Kiểm tra trực tiếp 32 dòng năm và 140 dòng quý Vietcap của SSI, VND, HCM, VCI. Không có dòng năm iss124 dương. Bốn dòng quý dương gồm VND quý I/2019 3.485.290.187 đ, quý IV/2019 51.007.193.508 đ, VCI quý I/2019 3.073.975.460 đ và quý II/2020 75.385.723.196 đ. Dấu dương có thể là hoàn nhập hoặc điều chỉnh. Không đủ bằng chứng để tự đổi dấu. Bốn ngoại lệ này không chứng minh rằng tổng TTM hiện nay dương.

| Mã | Vietcap iss124 FY2025 | VNDIRECT 700046 gốc FY2025 |
|---|---:|---:|
| SSI | -3.081.274.818.853 | 3.081.274.818.853 |
| VND | -1.566.999.684.128 | 1.566.999.684.128 |
| HCM | -772.993.159.827 | 772.993.159.827 |
| VCI | -1.536.278.727.103 | 1.536.278.727.403 |

VNDIRECT dùng quy ước chi phí dương trong những dòng trên. Bộ chuyển đổi đã xử lý riêng theo nguồn. VCI còn lệch trị tuyệt đối 300 đồng. Không sửa số. Chuyển FVTPL_SIGN thành cảnh báo vì hai dòng này không nằm trong công thức RI và P/B. Giữ khóa nếu thiếu chỉ tiêu, sai kỳ, sai vốn mẹ hoặc ROE không hợp lệ. Kiểm thử thay dấu xác nhận giá trị RI và P/B không đổi.

### B · Đã có khóa trước khi tính cổ tức ngân hàng

bank_ri gọi returns trong engines/v2_common.py trước phép chia. Điều kiện 0 ≤ g < min(Ke, ROE) áp dụng cả khi nhập ROE mục tiêu. Do đó 0 < 1 − g/ROE ≤ 1. Kiểm thử ép ROE −10%, 0%, 1%, 3% với g 3% đều phải nhận GROWTH_DOMAIN. Giữ nguyên công thức.

Kiểm tra chéo VNDIRECT FY2025 theo mã 23000 chia bình quân vốn mẹ đầu và cuối năm (14000 trừ 14240) cho ROE VCB 16,74%, MBB 21,57%, ACB 17,56%, TCB 16,03%. Đây là phép kiểm tra miền giá trị riêng trên bản API, không ghi đè dữ liệu hồi tố VCB. Khóa toán học không đảm bảo cổ tức thực tế sẽ được chi trả.

## Giả định và cách chạy lại

- Beta trên giá điều chỉnh với VN-Index qua tuần liền nhau, ít nhất 80 cặp. Mẫu V3 bổ sung chín chuỗi giá từ VNDIRECT, mỗi chuỗi có 92 cặp khi kiểm tra tại mốc 25/12. Ke theo Rf 4,48%, ERP 6,50%, sàn 9,5%. WACC dùng nợ thực và vốn hóa, sàn 8%. Không tính WACC cho bảo hiểm và chứng khoán. Tăng trưởng dài hạn đề xuất 2,75% là trung điểm dải người dùng chọn.
- Tỷ lệ chi trả ước tính bằng lợi suất cổ tức công ty mẹ nhân P/E cùng ngày cuối tháng 12 tại VNDIRECT, lấy trung vị 3–5 năm. Các đại lượng có thể khác kỳ ghi nhận. Tỷ lệ này dùng để thử giả định, không phải nghị quyết trả cổ tức. Không lấy tổng chi tiền hợp nhất hay EPS, P/E của CafeF. Khi không đủ ba năm, ghi rõ giả định minh họa 30%.
- Tăng trưởng chỉ lấy tỷ lệ trên hai FCFF dương của hai năm kề nhau. Giới hạn hạ tầng −2% đến 10%, công nghệ 3% đến 15%, xây dựng −2% đến 8%. Điều chỉnh biên bằng nửa khoảng cách giữa trung vị và TTM, tối đa ±3 điểm phần trăm. Chênh lệch sau thuế chỉ cộng một lần vào từng dòng dự báo. Không thay số quan sát gốc.
- Đầu nguồn kiểm tra gồm trading.vietcap.com.vn/api/iq-insight-service/v1/company/ theo mã với financial-statement, api-finfo.vndirect.com.vn/v4/ với financial_statements, stock_prices và ratios. Dữ liệu bổ sung lưu ở fixtures/sector_rates.json và kiểm SHA-256 trong risk.py.
- Chạy python audit_system.py cho bộ đóng băng, hoặc python audit_system.py --live để yêu cầu dữ liệu mới. Chế độ trực tuyến phụ thuộc mạng và có thể khác bảng này. Hai chế độ dùng mật khẩu kiểm thử ngẫu nhiên trong tiến trình riêng và SQLite tạm. Xem README.md để cấu hình mật khẩu thật.
