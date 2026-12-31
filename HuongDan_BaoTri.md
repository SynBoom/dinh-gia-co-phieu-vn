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
- Khi mở mã trực tuyến, tải mới năm nguồn. Xem quy tắc đồng thuận bên dưới. Chỉ giữ bộ trọng tài cũ khi tái hiện dữ liệu đóng băng.
- share_votes lưu bằng chứng, share_state lưu trạng thái. Đồng thuận trực tuyến mới thay xác nhận tay. Nếu thiếu cặp khớp, số mới tăng trên 0,1% làm mất hiệu lực xác nhận cũ. Đối chiếu thông báo chính thức trước khi chọn số và nhập căn cứ. Dưới hai nguồn thì tải lại. Không xóa snapshots để đặt lại.
- Báo cáo năm lấy kỳ chung mới nhất đã công bố đến phiên giá. Khi quý IV ra trước FY chỉ dùng bốn quý rời cho TTM, không đổi nhãn thành FY. Bảo toàn lịch sử VCB và niên độ tháng 6 của CTD. Ngày trong tên ZIP, ca VNM, phiên bản VCB và biên bản cũ là bằng chứng bất biến. Không thay các mốc đó mỗi năm.
- Thẻ chuẩn hóa dùng doanh thu TTM × trung vị 5 biên EBIT năm × (1 − thuế) + khấu hao − 1,1 × khấu hao với thay đổi vốn lưu động bằng 0. Chiết khấu WACC 10 năm cho hạ tầng, 5 năm cho sản xuất và công nghệ, cộng tiền trừ vay và lợi ích thiểu số một lần. Đây là giả định bảo trì, chưa chứng minh dự án có lãi. Nếu dòng cơ sở không dùng được thì không lưu giá tham chiếu làm giá chính.
- Thêm ngành bằng cách đối chiếu ICB và báo cáo mẫu, thêm bộ chuyển đổi, quy tắc phân ngành trong market_v3.py, playbook và plugin riêng cùng registry. Khai báo chỉ tiêu, mô hình, tỷ lệ, điều kiện khóa và bằng chứng. Kiểm thử sai ngành, dấu kế toán, niên độ, giá và cổ phiếu trước khi nối giao diện.

## 4. Vận hành Streamlit Community Cloud và GitHub

1. Trong trang quản trị ứng dụng chọn Settings → Secrets. Đặt APP_PASSWORD theo cú pháp TOML với giá trị chuỗi trong dấu nháy kép. Dùng mật khẩu dài ngẫu nhiên riêng. Lưu và reboot nếu cần. Kiểm tra phiên cũ bị yêu cầu đăng nhập lại. Windows đọc biến môi trường hoặc .env tại gốc. Không đưa mật khẩu vào Git hay Actions. Giới hạn người có quyền sửa mã và Secrets.
2. Khi trang ngủ, mở https://dinh-gia-co-phieu-vn.streamlit.app/ và bấm nút đánh thức nếu xuất hiện. Nếu vẫn treo, vào Manage app → Logs, xem lỗi đầu tiên rồi Reboot. Xuất lịch sử trước khi đóng phiên vì Cloud không bảo đảm lưu đĩa lâu dài. Windows sao lưu hose.sqlite3 sau khi đóng ứng dụng.
3. Nếu gặp ModuleNotFoundError, đối chiếu môi trường Python và thêm gói chạy thật vào requirements.txt, gói kiểm thử vào requirements-dev.txt. Cài lại trong môi trường sạch, chạy kiểm thử rồi commit. Kiểm tra ứng dụng đang bám nhánh main và đúng app.py. Nếu bản mới lỗi, dùng git revert với SHA của commit lỗi, chạy lại kiểm thử và đẩy bản hoàn tác. Không ghi đè lịch sử Git.
4. GitHub → Actions → Kiểm thử đăng nhập và đánh thức Streamlit mỗi 6 giờ. Lịch dự kiến 01:17, 07:17, 13:17, 19:17 giờ Việt Nam. Có thể chọn Run workflow để thử ngay. Chromium mở trang công khai của ứng dụng, bấm nút đánh thức nếu cần rồi đợi tối đa 180 giây để thấy đồng thời tiêu đề đăng nhập đúng ứng dụng, ô mật khẩu và nút đăng nhập. Không đăng nhập, không cần Secrets. HTTP 200 hoặc chỉ bấm nút chưa được tính là đạt. Nếu trượt, kiểm tra URL, giao diện đánh thức, tiêu đề trong auth.py, nhật ký Streamlit và trạng thái GitHub Actions. Khi đổi nội dung trang khóa, cập nhật cloud_wake.py và test_cloud_wake.py. Lịch GitHub có thể trễ hoặc ngừng. Kiểm thử này không bảo đảm hoạt động 24/7.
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

### Phụ lục vận hành cho bản mở rộng

**Tìm lỗi phân ngành.** Từ market_v3.MarketFeed.catalog, lấy ICB cấp 4 và kiểm tra specialized trong sector_policy.py trước khi xem BRANCHES và sector_playbooks.yaml. engines/registry.py tập hợp các bộ máy được hỗ trợ. Mã HVX thiếu ICB được xác minh theo tên doanh nghiệp xi măng. Khi xuất hiện ICB lạ, kiểm tra tên doanh nghiệp, cơ cấu doanh thu và báo cáo trước khi thêm tuyến. Lệnh python audit_system.py --live --strict kiểm tra lại danh mục ba sàn và báo mã chưa phủ. Một mã có tuyến vẫn có thể thiếu BCTC hoặc bị khóa giá.

- engines/holding.py tính ROE bình quân 5 năm từ LNST mẹ chia bình quân vốn mẹ đầu và cuối năm. Cần sáu số dư năm. Vốn mẹ bằng bsa78 trừ bsa210. P/B bằng (ROE − g)/(Ke − g), g không quá nửa ROE dương trong nhánh này. Điều chỉnh SOTP theo tỷ đồng ròng thuộc mẹ, nhân một tỷ rồi cộng đúng một lần. Không cộng toàn bộ giá trị công ty con. Cảnh báo NCI và nợ hợp nhất giúp kiểm tra khả năng chuyển tiền thực về mẹ.
- Hàng không, viễn thông và dịch vụ được chỉ định dùng engines/v3_cash.py và midcycle.py. Mô hình dùng doanh thu kỳ đang xem, biên EBIT trung vị 5 năm, CAPEX duy trì bằng 1,1 lần khấu hao. Kiểm tra bsa56 và bsa71 bao gồm cả vay và thuê tài chính. Đối chiếu thuyết minh nếu nguồn gộp khác. Không tự vốn hóa thuê hoạt động ngoài bảng. Nếu FCFF chuẩn hóa âm, giữ cảnh báo thay cho giá giả. Nông nghiệp có thêm thẻ tham chiếu kể cả khi dòng tiền quan sát dương.
- Y tế và dược phẩm dùng FCFE. DDM đối chiếu bằng LNST mẹ × tỷ lệ trả cổ tức × (1 + g dài hạn) chia (Ke − g dài hạn) và số cổ phiếu. Khi thiếu dữ liệu chi trả, chỉ bật đối chiếu sau khi nhập tỷ lệ dương. Không nhập tỷ lệ trên mệnh giá.

**Năm nguồn số cổ phiếu.** ui/market.py lấy VNDIRECT, Vietstock và CafeF như bảng phần 2. share_sources.py đọc thêm hai hồ sơ sau.

| Nguồn | Bằng chứng và điểm cần kiểm tra |
|---|---|
| Vietcap | trading.vietcap.com.vn/api/iq-insight-service/v1/company/{MÃ}, data.ticker và numberOfSharesMktCap. Đây là số dùng tính vốn hóa do nguồn cung cấp. Không thay bằng issueShare hoặc freeFloat. organCode có thể khác ticker, ví dụ VIETJET. |
| Simplize | simplize.vn/co-phieu/{MÃ} chứa __NEXT_DATA__. Đọc props.pageProps.summary.outstandingSharesValue, kiểm tra cả hai ticker. Dùng buildId hiện hành cho /_next/data/{buildId}/co-phieu/{MÃ}.json?ticker={MÃ}. Khi đổi build quay lại trang công khai. Giá trị có thể làm tròn. |

Mỗi nguồn tính một phiếu, dù đọc được cả trang và API. Năm nhà cung cấp không bảo đảm năm chuỗi thu thập độc lập. Ngưỡng nghiêm ngặt là (max − min)/min < 0,001. Số chênh đúng 0,1% không khớp. Tìm các nhóm mà mọi cặp cùng khớp. Ưu tiên nhóm tăng khớp đúng tỷ lệ hoặc lượng phát hành trong cửa sổ 90 ngày, sau đó nhóm lớn hơn, rồi số phiếu trùng tuyệt đối. Nếu vẫn hòa, thứ tự lựa chọn là Vietstock, Vietcap, CafeF, VNDIRECT, Simplize. Khi thấy hai nhóm, đối chiếu thông báo hiệu lực. Ngày sự kiện không chứng minh ngày hiệu lực. Không lấy lịch làm phiếu thứ sáu, không suy ngược từ giá thị trường.

Thẻ kiểm tra vốn góp bsa80 chia 10.000 có thể lệch do làm tròn, cổ phiếu quỹ, thay đổi vốn sau kỳ hoặc mệnh giá khác. Khi chưa đồng thuận, dùng khung trên hai thẻ kỳ. Nguồn thiếu số chỉ hiện trạng thái, không tạo nút chọn 0. Nếu báo lỗi tuần nhưng mã vẫn mở được, kiểm tra riêng nguồn bị thiếu trong Summary.

**Đăng nhập trên thiết bị.** device_cookie.py ghi cookie vn_intrinsic_device có nonce ngẫu nhiên, thời hạn 365 ngày gia hạn khi đăng nhập lại bằng cookie, chữ ký HMAC-SHA256 với khóa dẫn xuất từ APP_PASSWORD. Cookie chỉ dùng HTTPS hoặc localhost để thử. Cookie do thành phần trình duyệt đặt nên không có HttpOnly. Xem cookie như thông tin bí mật, không chia sẻ bản xuất trình duyệt, không đưa JavaScript không tin cậy vào ứng dụng. Trên thiết bị công cộng bỏ chọn ghi nhớ. Đăng xuất xóa cookie hiện tại. Khi mất thiết bị, đổi APP_PASSWORD thành chuỗi mạnh chưa từng dùng. Không dùng lại mật khẩu cũ vì token cũ chưa hết hạn có thể hợp lệ lại. Chặn cookie, xóa dữ liệu trang hoặc dùng trình duyệt riêng tư có thể yêu cầu đăng nhập lại. Ghi nhớ đăng nhập không lưu lịch sử cá nhân trên Cloud.

**Universal Formal Verification.** Cài requirements-dev.txt và chạy python -m pytest -q test_formal.py --hypothesis-show-statistics. SymPy rút gọn hiệu RI và DDM về 0 theo mô hình vốn sạch với D1 = B × (ROE − g), ROE > g và Ke > g. Nhánh chứng khoán kiểm tra cả năm bước và phần tiếp diễn. Với DCF, đặt x = 1 + g > 0. Mỗi hệ số của các lũy thừa x là dương nếu dòng cơ sở dương, tái đầu tư dưới 100%, tăng trưởng dài hạn không âm và thấp hơn cả tỷ suất chiết khấu lẫn lợi suất ổn định. Đạo hàm theo x cũng là đạo hàm theo g. Kết luận không áp dụng nếu đồng thời thay đổi tỷ lệ tái đầu tư hoặc rủi ro.

Hypothesis sinh 500 bộ tham số dùng chung cho từng nhánh trong mỗi lần thử. Kiểm tra cầu nối, Ke/WACC, dấu, chiết khấu, lũy kế SOTP/RNAV, điều kiện khóa và giá mỗi cổ phiếu. Chứng minh chỉ bao phủ các biểu thức đã nêu. Dùng test_market_browser.py cho Playwright trên sáu mẫu trích từ nguồn công khai. coverage_sample.py kiểm tra SHA-256 của các bản rút gọn. source_sha256 trong từng mẫu là dấu vân tay phản hồi gốc trước rút gọn. Phép thử xung đột MBB cố ý thay phiếu sau khi đã kiểm tra dữ liệu thực.

## Lấp chỗ trống theo từng trường trên cả ba sàn

1. Mở **Thông tin tham khảo → Nguồn từng trường**. Trong company_profile.py, các yêu cầu độc lập có thể chạy song song. Hàm normalizer.coalesce chọn theo thứ tự Vietcap → VNDIRECT → Simplize → Vietstock → CafeF cho trường mà nguồn có công bố, không phụ thuộc thứ tự phản hồi. Tên, sàn và ICB 2/3/4 có thể đến từ các nguồn khác nhau. Kiểm tra icbCodeLv và industryLevel trước khi đổi ánh xạ. Không đổi mã ngành riêng Simplize thành ICB. Nếu chưa xác nhận được sàn hoặc mô hình thì dừng phần phụ thuộc.
2. Giá VNDIRECT và CafeF được kiểm tra chéo. Nếu thiếu, kiểm tra thêm bộ giá Simplize có giờ chốt và _stockTrade của Vietstock đã kết phiên, quy đồng từ đồng sang nghìn đồng. Không dùng currentPrice không có ngày của Vietcap. Thiếu hai báo giá hợp lệ cùng phiên hoặc giá mâu thuẫn thì khóa. Thanh khoản thiếu hiển thị riêng. Hàm risk.adjusted thử adClose rồi GiaDieuChinh theo trang. Chỉ ghép khi có ít nhất 5 ngày chung và sai khác từng ngày dưới 0,1%. Nếu khác cơ sở thì giữ nguyên chuỗi dài hơn. Beta vẫn cần tối thiểu 80 cặp tuần. Room và giao dịch ngoại lấy từng trường Vietstock, CafeF. So ngày sự kiện Simplize và CafeF, giữ tin mới hơn. Ngày sự kiện chỉ để tham khảo.
3. Khi API lỗi 403/503 hoặc trả rỗng, kiểm tra sources.Feed.reports, assemble, alternative. Cả IS, BS và CF phải cùng nhà cung cấp có năm chung, ưu tiên Vietcap → VNDIRECT → CafeF. Bộ Windows ngân hàng cũ chỉ có IS và BS được giữ riêng để tái hiện. Không lấp chỉ tiêu kế toán bằng nguồn khác.
4. Đối chiếu share_votes và share_sources.DISCLOSURES. [BCTC riêng MSN quý III công bố 22/10/2026, trang 29](https://staticfile.hsx.vn/Uploads/UploadDocuments/2506950/20261022%20-%20MSN%20-%20Bao%20cao%20tai%20chinh%20rieng%20le%20Q3.2026%20-%20signed.pdf#page=29) ghi 1.460.374.611 CP phổ thông và 74.576.470 CP ưu đãi. Chỉ ưu tiên tổng khi có nguồn trả đúng tổng và một phiếu độc lập nữa khớp trong ngưỡng. Không cộng thêm vào số nguồn đã báo. Vốn hóa dùng thị giá phổ thông là số quy đổi. Khi phát hành, chuyển đổi hoặc thêm mã, kiểm tra mục cổ phiếu lưu thông, ngày công bố, cập nhật bằng chứng và kiểm thử trước/sau ngày đó. Nếu chỉ có một phiếu thì vẫn giữ khóa.
5. Chạy `python -m pytest -q test_coalescing.py test_report_backup.py test_market_browser.py`, sau đó `python quality.py` trên nguồn và bản giải nén sạch. Tái hiện lỗi từng trường và lỗi giữa chừng khi đang tải BCTC. Không cập nhật checksum để bỏ qua lỗi.

## Bảo trì sau kiểm toán 71 mã

### 1. Chuyển sàn và ngày giao dịch

Kiểm tra company_profile.quotes, normalizer.raw, risk.adjusted và sources.Feed.detail. Đối chiếu mã và ngày. Ví dụ PVS có danh mục mới HOSE và lịch sử HNX, lấy phiên cuối có khớp lệnh. Không mang giá phiên sau về phiên trước. Vẫn phải từ chối giá sai mã, trùng ngày, khác phiên, sai biên hoặc thiếu kiểm chứng độc lập. Beta dùng adClose, vốn hóa dùng close.

### 2. Cổ tức hạ tầng

sector_rates.payouts dùng P/E nhân lợi suất tiền mặt cùng ngày tháng 12 để ước tính phần trăm chi trả. Đây là chỉ báo thay thế, cần đọc nghị quyết khi có chi trả bất thường. engines/v3_common.sustainable xét năm FY gần nhất và bốn năm trước. Tỷ lệ người dùng chọn, trung vị lịch sử và ít nhất 3 năm riêng biệt phải nằm trong đoạn 20–100%. Năm thiếu không bỏ phiếu. Khi FCFF không dương và có D1, ui/new_sectors.one tách kết quả không đạt thành minh họa. PVD, POW và VSC không được có giá chính từ nhánh này. ACV thiếu D1 vẫn có thể xem chuẩn hóa. Không áp quy tắc này cho BVH.

### 3. Tiền và vốn đầu tư sản xuất

Đối chiếu bsa5 với tổng đầu tư tài chính ngắn hạn, VNDIRECT 11200 và CafeF 120. Không cộng thêm bsa6 hoặc một khoản tiền gửi đã nằm trong tổng. Kiểm tra cả ngày đầu và cuối kỳ. Vốn đầu tư từng kỳ bằng vốn chủ hợp nhất cộng vay ngắn và dài hạn rồi trừ tiền và bsa5. ROIC dùng NOPAT chia bình quân hai số dư. Nếu thiếu một đầu kỳ, ROIC trên thẻ giữ cách tính tiền mặt cũ và cần kiểm tra lại dữ liệu. Cầu nối vẫn dùng số cuối kỳ khi có. Nếu thiếu bsa5 cuối kỳ, giao diện nêu rõ giới hạn. Khi tiền gửi bị cầm cố, phục vụ hoạt động hoặc có rủi ro giảm giá, đây chỉ là giả định toàn bộ có thể quy đổi. Không coi phần cộng vào là chắc chắn thu hồi được.

### 4. Cảnh báo phạm vi hợp nhất

v3_data.Reports.scope_break lấy quý IV bằng FY trước trừ ba quý đầu cùng năm. So bình quân doanh thu 9 tháng mới với quý IV và so CFO/doanh thu của hai giai đoạn. Ngưỡng đồng thời là 30% tương đối và 0,15 tuyệt đối. Chỉ áp dụng khi đủ số liệu, doanh thu dương và năm tài chính kết thúc tháng 12. Trường hợp FPT cần đọc thuyết minh thay đổi phương pháp hợp nhất. Tính mùa vụ cũng có thể kích hoạt cảnh báo. Không dùng cảnh báo để tự sửa dòng tiền hay kết luận chắc chắn phạm vi đã thay đổi.

### 5. Sàn tham chiếu tập đoàn

Truy vấn VNDIRECT v4/ratios với ratioCode PRICE_TO_BOOK, sắp ngày giảm dần, 2.000 bản ghi, cache một ngày. Chỉ nhận đúng mã, ngày duy nhất không sau ngày định giá, P/B dương. Mỗi năm từ FY−4 đến FY phải có ít nhất 150 phiên thuộc tối thiểu 10 tháng. Lấy trung vị mỗi năm rồi trung vị 5 mức để các năm có trọng số như nhau. Luôn nhân vốn mẹ với mức lớn hơn giữa P/B theo ROE và sàn trước khi cộng SOTP. Thiếu lịch sử thì giữ công thức ROE và cảnh báo. Giá mỗi cổ phiếu = (giá trị nền + chênh lệch SOTP theo tỷ đồng × 10⁹) / số cổ phiếu. Chênh lệch âm hay dương đều giữ nguyên sàn P/B của giá nền. Chỉ nhập phần chưa phản ánh trong giá nền vì P/B lịch sử có thể đã phản ánh một phần giá trị công ty con. Kiểm tra VIC với 7.762.186.429 cổ phiếu, nhập 501,65 tỷ phải tăng khoảng 64,63 đ/cp. Không cộng thêm vốn hóa công ty con hoặc trừ thêm 20%. Sàn phản ánh định giá thị trường lịch sử, có thể duy trì mức đắt quá cao. Xem giá trước sàn khi ra quyết định.

### 6. Kiểm chứng và ghi nhớ thiết bị

Mở khung kiểm chứng ngay dưới hai thẻ để đọc số trước làm tròn của mô hình, kỳ và số cổ phiếu. DCF có dòng từng năm, TV và hiện giá. RI, P/B, RNAV, DDM không cần giả lập 5 năm FCFF. Kỳ bị khóa hiển thị lý do. Dấu âm giữ trong bảng kiểm chứng.

Trên thiết bị riêng, chọn ghi nhớ rồi lưu dấu trang sau khi vào ứng dụng. auth trên URL là mã nhận diện từ nonce ngẫu nhiên. Bằng chứng đăng nhập có chữ ký HMAC nằm trong cookie và localStorage của cùng trình duyệt, hiệu lực 365 ngày và gia hạn khi khôi phục. Trên HTTPS cookie dùng Secure và Partitioned. Nếu trình duyệt không gửi cookie, ứng dụng kiểm tra chữ ký và hạn của bằng chứng trong localStorage ngay cả khi mở địa chỉ gốc. Khi mở dấu trang cũ, ứng dụng tự cập nhật mã nhận diện theo bằng chứng hợp lệ trên máy. Chỉ có URL thì vẫn phải đăng nhập. Nếu gặp lỗi, mở https://dinh-gia-co-phieu-vn.streamlit.app/ trong đúng hồ sơ Edge hoặc Chrome đã đăng nhập, kiểm tra thông báo về bộ nhớ và cài đặt xóa dữ liệu trang khi đóng trình duyệt. Cả hai cơ chế đều cần bảo vệ trước mã JavaScript không tin cậy. Không ghi giá trị bằng chứng vào log, URL hoặc bản xuất. Đăng xuất xóa dữ liệu thiết bị. Nếu mất thiết bị, thay APP_PASSWORD bằng mật khẩu mới chưa từng dùng. Không thể khôi phục chỉ bằng link khi xóa toàn bộ dữ liệu, dùng vùng lưu trữ khác hoặc chặn lưu trữ.

Khi đổi quy tắc, chạy python quality.py trên nguồn và bản sạch. Kiểm tra riêng test_philosophy_invariants.py, test_market_browser.py và test_ui_e2e.py. Khi ROIC thay đổi, gói phản biện cũ sai dấu vân tay phải bị từ chối. Không sửa các tệp chuẩn để ép khớp.

## Nhật ký giao dịch cá nhân

1. Trong Streamlit Community Cloud, mở ứng dụng định giá → Settings → Secrets. Giữ nguyên APP_PASSWORD, JOURNAL_PASSWORD và mọi cấu hình khác. Thêm một dòng ở đầu tệp, trước các nhóm có dấu ngoặc vuông. Thay DEPLOYMENT_ID bằng ID triển khai thật. Không đưa URL thật vào GitHub.

```toml
TRADELOG_URL = "https://script.google.com/macros/s/DEPLOYMENT_ID/exec"
```

2. Giữ quyền Google Apps Script ở **Chỉ mình tôi**. Khi đổi bản triển khai, cập nhật URL trong Secrets nếu đường dẫn thay đổi. Chỉ dùng đường dẫn /exec, không thêm tham số. Lưu Secrets có thể làm ứng dụng khởi động lại.
3. Đăng nhập trang định giá, mở Nhật ký giao dịch, nhập mật khẩu riêng rồi chọn Mở nhật ký giao dịch. Kiểm tra tab mới bằng tài khoản Google chủ sở hữu. Nút Khóa nhật ký chỉ khóa lối vào trên Streamlit. Đóng riêng tab Google sau khi dùng trên máy chung.
4. Streamlit không lưu nhật ký và không cần JOURNAL_DATABASE_URL. Không có thao tác chuyển hoặc xóa dữ liệu cũ. Dùng cùng URL Google trên điện thoại và máy tính. Mỗi tuần chọn Sao lưu tất cả trong TradeLog và lưu JSON ở nơi riêng tư. Bản Windows độc lập, dùng Nhập bản sao để phục hồi và kiểm tra số lệnh, phương pháp và ảnh. Khi cần hoàn tác, revert commit đổi giao diện. Giữ nguyên các bản sao và kho cũ.

### Ghi nhớ và thu hồi quyền

- Trên thiết bị cá nhân, chọn ghi nhớ ở lần đăng nhập chứng khoán, sau đó chọn **Ghi nhớ nhật ký trên thiết bị này** khi mở nhật ký. Mục thứ hai mặc định tắt. Trình duyệt lưu bằng chứng riêng có chữ ký cho nhật ký trong tối đa 365 ngày, gắn với lần đăng nhập chính trên thiết bị, hai mật khẩu và URL triển khai. Nếu không chọn, rời tab hoặc hết phiên 30 phút thì phải nhập lại. Đóng trình duyệt khi dùng chế độ riêng tư, xóa dữ liệu trang hoặc chuyển trình duyệt có thể làm mất ghi nhớ.
- **Khóa nhật ký** xóa ghi nhớ riêng. **Đăng xuất khỏi thiết bị** xóa cả hai trong trình duyệt này. Đóng các tab đã mở. Các nút này không đăng xuất Google.
- Muốn ngừng chia sẻ toàn bộ trang, vào Manage app → Settings → Secrets, đổi APP_PASSWORD. Chỉ đổi JOURNAL_PASSWORD nếu muốn thu hồi riêng lối vào nhật ký. Khi đã chia sẻ cả hai, đổi cả hai thành hai mật khẩu mới khác nhau và chưa từng dùng. Giữ TRADELOG_URL và cấu hình khác rồi Save. Sau khi máy chủ nạp giá trị mới, thử tải lại trên máy từng ghi nhớ. Mật khẩu dùng chung không hỗ trợ khóa từng người. Không dùng lại giá trị cũ vì có thể khôi phục hiệu lực của bằng chứng cũ.
- Nếu người khác đã đăng nhập tài khoản Google của bạn, đăng xuất các phiên đó trong phần Bảo mật tài khoản Google. Giữ quyền của ứng dụng web ở Chỉ mình tôi. Đổi mật khẩu Streamlit không khóa đường dẫn trực tiếp trên tài khoản Google đã được cấp quyền.
- Khi mở từ Zalo, giữ nguyên liên kết gốc. Sau khi chọn ghi nhớ, tìm dòng **Đã lưu đăng nhập trên trình duyệt này**. Dòng này xác nhận đã đọc lại được dữ liệu vừa ghi, chưa bảo đảm dữ liệu còn sau khi thoát. Nếu khi mở lại xuất hiện **Không tìm thấy đăng nhập đã lưu**, hãy so sánh hồ sơ trình duyệt, thử ngay trong một tab mới của cùng cửa sổ và kiểm tra thiết lập xóa dữ liệu khi đóng. Nếu báo **không còn hiệu lực**, kiểm tra thay đổi mật khẩu và hạn phiên. Không gửi cookie hoặc nội dung bộ nhớ trình duyệt để chẩn đoán.
