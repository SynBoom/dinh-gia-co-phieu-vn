# Cẩm nang Bảo trì & Phát triển Toàn diện Hệ thống

**Định giá Nội tại chứng khoán Việt Nam** · HOSE, HNX và UPCOM

Khi thấy giá bất thường, ghi lại mã, sàn, chế độ, ngày giá, kỳ TTM/FY, nguồn BCTC và cảnh báo trên màn hình. Xuất lịch sử trước khi khởi động lại. Không công khai mật khẩu, khóa AI, tệp SQLite, ảnh Secrets hay lịch sử cá nhân. Dừng dùng kết quả bị nghi ngờ cho tới khi khớp báo cáo gốc.

## 1. Bản đồ mã nguồn và đường đi dữ liệu

| Nơi cần mở | Vai trò |
|---|---|
| app.py, auth.py | Đặt tiêu đề từ TITLE, xác thực trước khi nạp bảng điều khiển. So sánh dấu vân tay mật khẩu, chặn sau 5 lần sai trong 60 giây, kiểm tra lại phiên. |
| ui/dashboard.py, ui/common.py | Chọn nguồn, kỳ, mã và trang, xóa trạng thái khi đổi mã. Quản lý bố cục và kiểu hiển thị. |
| market_v3.py, sources.py | Tra danh mục 3 sàn, ICB, định tuyến mã, tải HTTP, kiểm tra ngày giá và chọn BCTC cùng nguồn. |
| normalizer.py, periods.py, v2_data.py, v3_data.py | Kiểm tra mã, giá, số lượng, kỳ và dấu. Dựng TTM, nhận diện phiên bản hồi tố và niên độ riêng. |
| vnd_reports.py, cafef_reports.py, cafef_v3.py | Đổi cấu trúc dự phòng, đọc tổng quan CafeF và xét các cặp đồng thuận. |
| ui/market.py, share_policy.py, ui/share_picker.py | Gọi trọng tài trước khi chọn bộ định giá, quản lý hiệu lực xác nhận và các nút chọn số. |
| store.py, cloud_session.py, ui/history.py | Cache công khai, SQLite, lưu hai cột trong snapshots, so giả định, xuất/nạp JSON riêng từng phiên. |
| config.yaml, sector_playbooks.yaml, sector_policy.py, funnel.py, ui/screening.py | Ngưỡng lọc, triết lý, ràng buộc ngành, sàng lọc và tính các kịch bản. |
| risk.py, recommendations.py, sector_rates.py, ui/auto.py | Giá điều chỉnh và VN-Index cho beta, gợi ý giả định, giải trình và đặt lại thanh trượt. |
| engines/models.py, registry.py, financials.py, dcf.py, manufacturing_fcff.py, retail_fcfe.py và valuation.py | Dữ liệu đầu vào, hợp đồng V1 và lớp tương thích. Sản xuất dùng FCFF/WACC, bán lẻ dùng FCFE/Ke. |
| engines/v2_common.py, v2_registry.py, bank_ri.py, realestate_rnav.py | Vốn mẹ và phiên bản, ngân hàng RI/DDM, bất động sản P/B và chênh lệch RNAV ròng một lần. |
| engines/v3_common.py, v3_registry.py, broker_ri.py, insurance_ddm.py, v3_cash.py | Chứng khoán RI, bảo hiểm DDM, hạ tầng FCFF dài hạn và DDM khi có cổ tức, công nghệ FCFF/FCFE, xây dựng kiểm tra phải thu và dòng tiền. |
| engines/midcycle.py, ui/midcycle.py | Tham chiếu riêng khi FCFF quan sát không dương. |
| ui/overview.py, comparison.py, scenarios.py, sectors.py, new_sectors.py | Thẻ mã và triết lý, đối chiếu TTM/FY, biểu đồ, kịch bản, bảng riêng V2/V3. |
| news.py, analyst.py, contract.py, evidence.py, v2_critic.py, ui/review.py, schemas/ | Tin tức, hợp đồng AI và kiểm tra bằng chứng. Không cho AI thay dữ liệu hay công thức. Không có tin hay lỗi API thì chỉ hiện định lượng. |
| fixtures/, sample/, replay/, FREEZE.json, v2_replay.py, v3_replay.py, run.py, run3.py | Dữ liệu đối chứng, checksum, tái hiện các cổng cũ. results/ chứa đầu ra cục bộ. |
| .streamlit/, .github/workflows/, requirements*.txt, pyproject.toml | Cấu hình triển khai, lịch chạy, thư viện, Ruff và mypy. quality.py gọi no_comments.py và bộ test_*.py. audit_system.py chạy ứng dụng qua AppTest. |

Một lượt mở mã đi qua xác thực → danh mục → giá và kỳ hợp lệ → trọng tài → giả định → bộ định giá → hiển thị → lưu theo yêu cầu. Khi tìm lỗi, kiểm tra bước đầu tiên sai. Ví dụ thiếu số cổ phiếu thì kiểm tra nguồn trước khi mở engines/.

## 2. Nguồn dữ liệu, ánh xạ và cách sửa khi API đổi

Các đường dẫn là hợp đồng đang sử dụng, có thể thay đổi. Đọc URL và tham số thực tế trong mã trước khi sửa. Chỉ truy cập nguồn công khai được phép. Không đưa cookie tài khoản vào mã.

| Nguồn | Đường dẫn và trường cần đối chiếu |
|---|---|
| Vietcap | trading.vietcap.com.vn/api/iq-insight-service/v1/company/{MÃ}/financial-statement. section lần lượt là INCOME_STATEMENT, BALANCE_SHEET, CASH_FLOW. Kiểm tra data.years, data.quarters, ticker, yearReport, lengthReport, publicDate và updateDate. |
| VNDIRECT | api-finfo.vndirect.com.vn/v4/ với stocks, industry_classification, stock_prices, ratios (OUTSTANDING_SHARES), financial_statements (ANNUAL và QUARTER). Kiểm tra reportDate, fiscalDate, numericValue, createdDate, modifiedDate và model. dchart-api.vndirect.com.vn/dchart/history cung cấp VNINDEX. |
| Vietstock | finance.vietstock.vn/{MÃ}-ctcp.htm. Đọc HTML, kiểm tra tiêu đề đúng mã và duy nhất một dòng Khối lượng lưu hành. Tránh nhầm niêm yết, khớp lệnh hoặc bình quân gia quyền. |
| CafeF | cafef.vn/du-lieu/Ajax/PageNew/ với DataHistory/PriceHistory.ashx, ChiSoTaiChinh.ashx (KlcpLuuHanh), RealtimePrice.ashx (RoomConLai, KhoiLuongNNMua/Ban), PriceRealTimeHeader.ashx, LichSuKien.ashx. Ngày sự kiện chỉ để xem. |
| Bảng CafeF | apiweb.cafef.vn/api/ với v2/BCTC/GetReportCDKT, v1/BCTC/GetReportDetail và v1/BCTC/GetReportLCTT. Hai ngoại lệ dùng GetSecurityLcttDetail.ashx và GetInsuranceKqkdDetail.ashx. TypeTime là NAM hoặc QUY. |

BCTC ưu tiên Vietcap rồi VNDIRECT rồi CafeF. Khi dự phòng, kiểm tra cả bộ cùng nguồn trước khi sử dụng. VNDIRECT dùng mốc cập nhật, CafeF dùng ảnh chụp hiện tại. Không suy ra ngày kiểm toán từ hai mốc này. Cổ phiếu ngân hàng dùng IS và BS cho mô hình. Giá vốn hóa phải cùng phiên, trong khoảng thấp nhất đến cao nhất của từng nguồn và thống nhất đơn vị đồng. Giá tính beta là chuỗi điều chỉnh riêng.

### Từ điển tra nhanh

Mỗi dòng đọc theo thứ tự từ trái sang phải trong từng ô. Mã CafeF có thể lặp giữa các mẫu. Chọn đúng ngành, đúng bảng trước khi tìm dòng. Nguồn đầy đủ nằm trong GENERAL của vnd_reports.py, bảng trong cafef_reports.py và đối chiếu trang PDF tại fixtures/v3/audit.csv.

| Nội dung | Khóa nội bộ | VNDIRECT | CafeF |
|---|---|---|---|
| Doanh thu thuần, giá vốn, lãi gộp | isa3, isa4, isa5 | 21001, 22100, 23100 | 10, 11, 20 |
| Lãi vay, bán hàng, quản lý | isa8, isa9, isa10 | 22510, 22110, 22200 | 23, 25, 26 |
| LNST hợp nhất, LNST mẹ thông thường | isa20, isa22 | 23003, 23000 | 60, 61 |
| Tiền, phải thu khách, tồn kho, tài sản | bsa2, bsa9, bsa15, bsa53 | 11100, 11310, 11400, 12700 | 110, 131, 140, 270 |
| Vay ngắn, ứng trước khách, vay dài | bsa56, bsa58, bsa71 | 13110, 13130, 13340 | 320, 312, 338 |
| Vốn hợp nhất, lợi ích thiểu số | bsa78, bsa210 | 14000, 14240 | 400, 429 theo mẫu thường |
| Khấu hao, lãi đã trả, CFO, CAPEX | cfa2, cfa14, cfa18, cfa19 | 22230, 31170, 32000, 32100 | HDKD_4, HDKD_16, HDKD_20, HDDT_22 |
| Vay, trả gốc, trả nợ thuê | cfa29, cfa30, cfa31 | 33300, 33400, 33500 | HDTC_33, HDTC_34, HDTC_35 |
| Ngân hàng, lãi thuần, dịch vụ, thu nhập hoạt động, chi phí, dự phòng | isb27, isb30, isb38, isb39, isb41 | 421900, 423200, 421701, 22200, 422900 | 3, 6, 24, 14, 16 |
| Ngân hàng, cho vay trước/sau điều chỉnh theo dòng nguồn và tiền gửi khách | bsb103, bsb104, bsb113 | 412000, 412100, 413300 | 160, 161, 330 |
| TT334 chứng khoán, lãi FVTPL, lãi cho vay, lỗ FVTPL, môi giới | iss115, iss120, iss124, iss42 | 700039, 700044, 700046, 621110 | 1, 3, 21, 6 |
| TT334 tài sản FVTPL, các khoản cho vay | bsa6, bss215 | 11210, 700001 | 112, 114 |
| TT232 bảo hiểm, phí gốc, phí thuần, doanh thu thuần | isi51, isi105, isi64 | 21410, 21440, 21001 | 2, 8, 15 |
| TT232 bồi thường, chi trực tiếp, lãi gộp bảo hiểm | isi65, isi86, isi87 | 22140, 22160, 23100 | 16, 41, 42 |

Không suy dư nợ ký quỹ thuần từ bss215 hoặc dự phòng bảo hiểm từ bsa70. Giữ nguyên bản gốc từng nguồn. Kiểm tra riêng dấu chi phí trong EXPENSES và mẫu PDF. Không dùng trị tuyệt đối để làm đẹp dòng tiền. Không suy số cổ phiếu từ vốn điều lệ.

### Khi một nguồn đổi cấu trúc

1. Chọn mã đang lỗi và mã đối chứng cùng mẫu. Ghi giờ Việt Nam, URL công khai, mã HTTP, kiểu phản hồi, kỳ và SHA-256. HTTP 403/429 thường liên quan quyền truy cập hoặc giới hạn. Chờ rồi thử lại có kiểm soát. HTTP 200 vẫn cần kiểm tra có trả HTML thay JSON hay không.
2. Trong trình duyệt mở F12 → Network → Fetch/XHR, tải lại trang doanh nghiệp, tìm mã và kỳ. So đường dẫn, tên trường, phân trang, đơn vị đồng/nghìn/triệu, báo cáo riêng hay hợp nhất, quý rời hay lũy kế. Loại cookie và thông tin cá nhân trước khi lưu mẫu.
3. Đối chiếu báo cáo kiểm toán cùng phiên bản và thuyết minh, gồm tối thiểu hai kỳ và tổng cộng. Ghi trang PDF, đơn vị và dấu. Nếu mất cột, dừng chỉ tiêu liên quan. Tuyệt đối không tự gán 0.
4. Thêm ca tái hiện trượt trước khi sửa. Đổi URL tại nguồn hoặc bộ chuyển đổi tương ứng. Nếu thay nhà cung cấp, trả đúng cấu trúc years/quarters, giữ dấu và mốc công bố, gắn tên nguồn mới. Không vá ở thanh trượt. Thử cả bộ khi nguồn chính lỗi và khi cả ba cùng lỗi.
5. Chạy lại mục 5, thử trực tuyến với mã đối chứng. So nguồn hiển thị, ngày cuối kỳ, số cổ phiếu, giá và đơn vị trước khi phát hành.

## 3. Hiệu chỉnh tham số và quy tắc nghiệp vụ

- Đơn vị thanh trượt là phần trăm. Bộ định giá nhận số thập phân. recommendations.cost co beta theo (2β+1)/3 trong 0,5–1,8. Ke thô bằng 4,48% + beta co × 6,50%, giới hạn 9,5–22%. WACC dùng cơ cấu vốn, Kd sau thuế và sàn 8%. Khi đổi Rf hoặc ERP hãy sửa cả sàn Kd, lời giải thích và kiểm thử tại recommendations.py, sector_rates.py, ui/auto.py. Ghi nguồn, ngày áp dụng, so kết quả trước và sau trên cùng dữ liệu.
- config.yaml có min_price theo đồng, mặc định 10.000, median_billion theo tỷ đồng khớp lệnh trung vị 20 phiên, mặc định 5. max_scan giới hạn số mã, shortlist giới hạn danh sách ngắn. manual_overrides thêm cảnh báo. Lưu rồi khởi động lại ứng dụng.
- Khi mở mã trực tuyến, ba phiếu được đọc mới. Hai số khớp nếu chênh lệch tuyệt đối chia số nhỏ hơn dưới 0,1%. Một cặp hoặc cả ba cặp khớp thì có đồng thuận. Hai cặp nối tiếp nhưng hai đầu lệch thì chờ xác nhận. Khi các số khớp gần đúng ưu tiên Vietstock, CafeF rồi VNDIRECT trong nhóm khớp. Đổi ngưỡng phải sửa cả cafef_v3.decide và share_policy.synchronize rồi thử đúng biên.
- share_votes giữ bằng chứng, share_state giữ trạng thái theo mã và chế độ. Khi nguồn không đổi có thể dùng lại xác nhận tay. Đồng thuận bằng hoặc cao hơn thay xác nhận. Nếu chỉ một nguồn tăng mới trên 0,1% trong khi cặp cũ chưa tăng, trạng thái REVIEW khóa giá trị/cp cho đến khi xác minh lại. Xác minh bằng thông báo hiệu lực, chọn số, nhập căn cứ và ngày rồi lưu. Dưới hai nguồn thì tải lại. Không xóa snapshots để sửa trạng thái. Bản Windows mẫu giữ đúng các nguồn cùng thời điểm.
- Báo cáo năm lấy kỳ chung mới nhất đã công bố đến phiên giá. Khi quý IV ra trước FY chỉ dùng bốn quý rời cho TTM, không đổi nhãn thành FY. Bảo toàn lịch sử VCB và niên độ tháng 6 của CTD. Ngày trong tên ZIP, ca VNM, phiên bản VCB và biên bản cũ là bằng chứng bất biến. Không thay các mốc đó mỗi năm.
- Thẻ chuẩn hóa dùng doanh thu TTM × trung vị 5 biên EBIT năm × (1 − thuế) + khấu hao − 1,1 × khấu hao với thay đổi vốn lưu động bằng 0. Chiết khấu WACC 10 năm cho hạ tầng, 5 năm cho sản xuất và công nghệ, cộng tiền trừ vay và lợi ích thiểu số một lần. Đây là giả định bảo trì, chưa chứng minh dự án có lãi. Nếu dòng cơ sở không dùng được thì không lưu giá tham chiếu làm giá chính.
- Thêm ngành bằng cách đối chiếu ICB và báo cáo mẫu, thêm bộ chuyển đổi, quy tắc phân ngành trong market_v3.py, playbook và plugin riêng cùng registry. Khai báo chỉ tiêu, mô hình, tỷ lệ, điều kiện khóa và bằng chứng. Kiểm thử sai ngành, dấu kế toán, niên độ, giá và cổ phiếu trước khi nối giao diện.

## 4. Vận hành Streamlit Community Cloud và GitHub

1. Trong trang quản trị ứng dụng chọn Settings → Secrets. Đặt APP_PASSWORD theo cú pháp TOML với giá trị chuỗi trong dấu nháy kép. Dùng mật khẩu dài ngẫu nhiên riêng. Lưu và reboot nếu cần. Kiểm tra phiên cũ bị yêu cầu đăng nhập lại. Windows đọc biến môi trường hoặc .env tại gốc. Không đưa mật khẩu vào Git hay Actions. Giới hạn người có quyền sửa mã và Secrets.
2. Khi trang ngủ, mở https://dinh-gia-co-phieu-vn.streamlit.app/ và bấm nút đánh thức nếu xuất hiện. Nếu vẫn treo, vào Manage app → Logs, xem lỗi đầu tiên rồi Reboot. Xuất lịch sử trước khi đóng phiên vì Cloud không bảo đảm lưu đĩa lâu dài. Windows sao lưu hose.sqlite3 sau khi đóng ứng dụng.
3. Nếu gặp ModuleNotFoundError, đối chiếu môi trường Python và thêm gói chạy thật vào requirements.txt, gói kiểm thử vào requirements-dev.txt. Cài lại trong môi trường sạch, chạy kiểm thử rồi commit. Kiểm tra ứng dụng đang bám nhánh main và đúng app.py. Nếu bản mới lỗi, dùng git revert với SHA của commit lỗi, chạy lại kiểm thử và đẩy bản hoàn tác. Không ghi đè lịch sử Git.
4. GitHub → Actions → Kiểm tra Streamlit mỗi 12 giờ. GET chạy 07:17 và 19:17 giờ Việt Nam theo lịch UTC. HTTP 200 chỉ xác nhận trang trả lời, có thể là trang ngủ hoặc đăng nhập. Lịch có thể bị trễ hoặc ngừng, không bảo đảm 24/7. Nếu cần luôn sẵn sàng, dùng máy chủ có cam kết thời gian hoạt động.
5. Actions → Kiểm toán hệ thống Chủ Nhật → Run workflow trên main để chạy ngay hoặc chờ 07:17 Chủ Nhật. Đọc Summary rồi mở bước đỏ ở Jobs. Điểm /5 kiểm tra quý, chữ ký, biểu đồ, đặt lại giả định và khung vị thế. Đọc cột trạng thái riêng. Khóa dữ liệu hợp lệ không đồng nghĩa lỗi chương trình. Chế độ strict báo lỗi nếu thiếu nguồn, thiếu phần giao diện, chuyển khỏi Vietcap hoặc mất trường ở phép thử dự phòng HPG. Nếu thấy ChiSoTaiChinh:KlcpLuuHanh=n/a, CafeF đã trả đúng tên trường nhưng không có giá trị. Không thay bằng số niêm yết. Hai nguồn còn lại được tự xác nhận nếu cùng khớp, nếu lệch hãy kiểm tra thông báo doanh nghiệp. Kiểm tra sự cố mạng trước khi kết luận đổi API. Xem mã trong log, chạy lại khi nguồn phục hồi. Không tự động thay nguồn chuẩn theo một lần thất bại.
6. Bật thông báo lỗi Actions trong cài đặt thông báo GitHub của tài khoản quản trị. Kiểm tra quyền chạy Actions và lịch trên nhánh mặc định. Kho công khai không hoạt động 60 ngày có thể bị tắt lịch. Vào Actions, chọn quy trình và bật lại nếu bị vô hiệu hóa. Xem [lịch GitHub](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) và [quản lý Streamlit](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app).

## 5. Quy trình giao việc cho AI và nghiệm thu

**Mẫu giao việc** — Đọc AGENTS.md, xác nhận SHA của main, tái hiện lỗi bằng mã, sàn, ngày và kỳ đã cho. Liệt kê tệp sẽ sửa và quy tắc cần giữ. Viết ca kiểm thử trượt trước. Không dùng khóa thật, không đổi mẫu gốc, không thêm chú thích trong mã. Trả kết quả kiểm thử, SHA và giới hạn còn lại.

1. P0. Lưu JSON/HTML công khai nguyên bản vào thư mục mẫu mới. Đính kèm manifest gồm nguồn, thời điểm, mã, sàn, đơn vị, niên độ, trang kiểm toán và SHA-256 từng tệp. Dùng Get-FileHash trên PowerShell. Giữ bộ cũ để tái hiện lỗi, không sinh kỳ vọng từ chính hàm vừa sửa.
2. P1–P2. Khóa bộ đọc và mô hình bằng kiểm thử ngoại tuyến. Thử sai mã, ngày tương lai, hai nguồn lệch 1.000 lần, biên 0,1%, tăng vốn, thiếu trường, dữ liệu lũy kế, hồi tố và tháng 1 khi chưa có FY. Bổ sung test_philosophy_invariants.py cho quy tắc mới.
3. P3–P4. Giả lập lỗi AI, phản hồi không hợp lệ, lỗi mạng, đăng nhập, hai phiên độc lập, lịch sử và trình duyệt. Chạy từ thư mục gốc trong Python 3.12 sạch.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python quality.py
python audit_system.py
python audit_system.py --live --strict
~~~

quality.py lần lượt chạy Ruff, No Comments, kiểm tra định dạng, mypy và toàn bộ Pytest gồm Playwright. Khi lỗi dùng python -m pytest -q test_long_term.py hoặc python -m pytest -q test_ui_e2e.py -x để tái hiện. Sau khi sửa phải chạy lại toàn bộ trên nguồn và trên gói sạch. Lượt trực tuyến cần mạng, có thể bị giới hạn theo IP. Không công bố kết quả ngoại tuyến thay kết quả thật. Trước khi đẩy, kiểm tra danh sách tệp thay đổi và loại bỏ dữ liệu riêng. Sau khi đẩy, xác minh SHA trên main, mở trang, thử một mã và xem lịch Actions.
