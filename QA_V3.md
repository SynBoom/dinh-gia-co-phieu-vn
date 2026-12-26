# Biên bản kiểm thử HOSE V3 · 26/12/2026

Bản nguồn qua python quality.py trên Linux, Python 3.12, Chromium headless, SQLite tạm, chặn mạng ngoài cho Python khi kiểm thử. Ruff, kiểm tra không chú thích, định dạng và mypy đạt. Pytest đạt 254 ca, 9 kiểm tra con. Có một cảnh báo tương thích pytest từ plugin anyio của môi trường chạy.

Playwright thử đường dẫn đúng sàn, vị trí thẻ FY và nút lưu, nhập mã lỗi, kéo thanh trượt, chuyển FY và TTM, lưu, xuất và nạp tệp JSON. Thử cả nhánh khóa VEA, CTD, xác nhận V2 cũ và trọng tài GMD. AppTest thử riêng hai phiên Cloud, ưu tiên key, xóa key, nhập tệp lỗi không lưu một phần và xác nhận thủ công khi ba nguồn xung đột. Không gửi khóa thật.

## Đối chiếu trực tuyến riêng, ngoài bộ test

Danh mục 412 HOSE, 299 HNX, 804 UPCOM. Sáu truy vấn sau lấy giá, báo cáo, 4 phản hồi CafeF và cổ phiếu. Cột ngày là ngày giá, không phải ngày hiệu lực tăng vốn. Các số dưới đây chỉ để đối chiếu phiên chạy.

| Mã | Sàn | Ngày giá | Giá đồng | Số cổ phiếu chấp nhận | Nguồn đồng thuận |
|---|---|---|---:|---:|---|
| GMD | HOSE | 25/12/2026 | 46.500 | 649.337.392 | CafeF và Vietstock |
| PVS | HNX | 23/12/2026 | 25.300 | 613.704.119 | 3 nguồn trong ngưỡng, có chênh lệch |
| ACV | UPCOM | 25/12/2026 | 33.300 | 3.582.324.023 | 3 nguồn |
| MBB | HOSE | 25/12/2026 | 17.250 | 10.268.630.600 | CafeF và Vietstock |
| HPG | HOSE | 25/12/2026 | 18.350 | 8.442.964.520 | 3 nguồn |
| MCH | HOSE | 25/12/2026 | 118.000 | 1.307.404.949 | 3 nguồn |

Gói thử thị trường fixtures/v3/market.zip gồm 151 tệp, SHA-256 909301911fe8e2a093d889b788e2aa2de127fd4f93b0f85f962fca521379bd8e. Đối chiếu 6 mã không đại diện cho khả năng lấy đầy đủ từng trường của toàn thị trường. Chưa chạy trực tiếp Windows, triển khai Cloud, thử IP máy chủ Streamlit hoặc gọi AI trả phí.
