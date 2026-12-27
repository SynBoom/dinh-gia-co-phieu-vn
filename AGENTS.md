# Hiến pháp dự án HOSE_V3

## Ranh giới và kiến trúc

Ứng dụng hỗ trợ 7 nhóm trên HOSE, HNX và UPCOM. Cổng 3 V3 mở rộng các quy tắc cục bộ của V2 bên dưới. Không thêm tín hiệu giao dịch hay tự động mua bán. Mọi thay đổi phải độc lập với PT-MI_Final và các nhánh đã khóa.

- sources.py đọc nguồn và định tuyến theo sector_playbooks.yaml. normalizer.py kiểm soát kỳ, giá và cổ phiếu. funnel.py sàng lọc, không dùng AI để sửa dữ liệu.
- valuation.py là API ổn định. engines/registry.py ánh xạ mã phương pháp tới Engine trong engines/models.py. Đầu vào gồm dữ liệu đã kiểm tra, mã, kịch bản, tham số và thay đổi biên. Đầu ra giữ hợp đồng snapshot. Không import Streamlit, SQLite hay máy khách mạng trong engines.
- engines/financials.py chọn FY hoặc TTM và chuẩn hóa chỉ tiêu. engines/dcf.py dùng chung phép chiết khấu thuận, nghịch. manufacturing_fcff.py dùng NOPAT, WACC và cầu nối EV sang vốn chủ. retail_fcfe.py dùng LNST công ty mẹ và Ke. Không trừ nợ lần hai.
- V2 định tuyến riêng tới bank_ri.py và realestate_rnav.py qua ui/sectors.py và v2_data.py. Không ép RI hay RNAV vào DCF. Không sửa công thức hai plugin V1 để thêm ngành.
- app.py điều phối dưới 200 dòng. ui/ chỉ trình bày và chuyển tương tác. Giá âm chỉ chặn hiển thị trên thẻ. Giữ nguyên số gốc khi tính và lưu.
- store.py giữ một SQLite. Không thay schema, khóa cache, lịch sử hoặc định dạng JSON nếu thiếu kế hoạch chuyển đổi và kiểm thử ngược. Không đóng gói .env, khóa, DB, dữ liệu riêng hoặc .venv.

## Điều cấm và khóa bắt buộc

1. Giữ dấu gốc isa8, cfa14, cfa18, cfa19. Cấm tự đảo dấu, thay thiếu bằng 0 hoặc lấy kỳ chưa công bố tại ngày giá. Không tự xác nhận kiểm toán nếu API không chứng minh.
2. FY lấy nguyên bảng năm. TTM ưu tiên FY cộng phần thay đổi cùng kỳ của các quý rời đã công bố. Đối chiếu IS và CF từng dòng với FY, lệch từ 1% hoặc khác 0 khi FY bằng 0 thì cảnh báo tạm tính, không tự hạ kỳ. Nếu thiếu phần cùng kỳ nhưng đủ bốn quý rời thì dùng bốn quý và cảnh báo. Thiếu dữ liệu thiết yếu, lũy kế chưa tách, sai ngày hoặc trùng quý thì khóa kỳ lỗi và nêu lý do. Không cộng số dư BS.
3. Vốn hóa dùng cổ phiếu đang lưu hành. Cấm lấy bình quân gia quyền hoặc vốn điều lệ chia mệnh giá làm số chính thức. Các cặp V1/V2 chỉ tái hiện mẫu lịch sử.
4. Đối chiếu giá đóng cửa chưa điều chỉnh VNDIRECT và CafeF cùng mã, cùng phiên. Khóa vốn hóa khi hai giá khác nhau, thiếu, không dương hoặc một nguồn vi phạm low ≤ close ≤ high.
5. Giữ g dài hạn nhỏ hơn tỷ lệ chiết khấu và tỷ suất sinh lời ổn định. WACC và Ke giảm dần hoặc bằng nhau từ thận trọng đến tích cực. Reverse DCF phải giải đúng tăng trưởng của chính dòng tiền lấy trong mô hình thuận.
6. Python toàn quyền tính toán. AI chỉ chọn bằng chứng, cảnh báo và khoảng thử thuộc hợp đồng. Cấm tự sinh số liệu, tự thay giả định hay ghi đè kết quả. Thiếu tin, lỗi mạng, sai schema, hết hạn mức hay không bảo đảm miễn phí phải về quant_only(). F09 và F12 chỉ sau phản biện thật đã xác thực, không phát từ định lượng, mô phỏng hay kiểm tra khóa.

## Shift Left

Không chuyển cổng khi còn lỗi. Ghi lại dữ liệu, phiên bản, lệnh và kết quả. Đổi công thức hoặc dữ liệu phải có phê duyệt trước khi đổi mốc đối chứng.

- P0. Khóa nguồn, đơn vị, dấu, ngày công bố, giá, cổ phiếu và SHA-256 ZIP Windows. Không ghi đè Golden Fixtures.
- P1. Kiểm tra chất lượng đầu vào, định tuyến, thanh khoản 20 phiên, lựa chọn kỳ, trùng và thiếu quý. Dữ liệu không đủ phải khóa hoặc lùi đúng quy tắc.
- P2. Kiểm thử offline toán học, kịch bản, dấu, biên, nghiệm ngược. Đối chiếu 36 dấu vân tay V1 trong fixtures/v1_regression.json, kể cả lý do bị khóa. Không tái sinh kết quả chuẩn từ bản đang sửa.
- P3. Mock và Replay kiểm tra bằng chứng, lỗi mạng, quota, không sửa số và không tốn phí. Không gọi API AI thật trong bộ test.
- P4. Streamlit, SQLite tạm và Playwright. Thử nhập đúng, sai, rỗng, ký tự đặc biệt, kéo thanh trượt, lưu hai kỳ, mở lại lịch sử. Phải phân biệt cảnh báo nghiệp vụ với ngoại lệ ứng dụng.

## Điều kiện bàn giao

Chạy python quality.py trước khi đóng gói và sau khi giải nén. Ruff lint, định dạng, mypy, toàn bộ test V1 và V2, fuzzing và trình duyệt phải đạt. Không bỏ qua test, không che ngoại lệ hay nới cấu hình để đổi lấy PASS. Sửa lỗi rồi chạy lại từ đầu. mypy strict cho lõi, chuẩn hóa, UI component, bộ lọc và test mới. Các ranh giới động cũ liệt kê trong pyproject.toml vẫn kiểm tra thân hàm. Không mở rộng ngoại lệ cho plugin mới.

## Quy tắc đa cổng
Không chỉ dùng 1 cổng AI miễn phí duy nhất, không khóa cứng provider trên OpenRouter, và phải kiểm thử xoay vòng đủ cả 3 cổng. Ưu tiên Gemini dự án Free không billing → OpenRouter :free với giá trần bằng 0 → FreeLLMAPI cục bộ OVH keyless. Không gửi khóa giữa các host. Thiếu khóa, 429, 503, timeout hay đầu ra sai phải chuyển cổng, lưu lý do đã lọc bí mật. Không coi mock là kiểm chứng live. Không gửi dữ liệu khi thiếu bằng chứng. Không tự thay đổi định giá.

## Năm luật bất biến chuyên môn

1. Sản xuất dùng FCFF. Mọi kịch bản chiết khấu theo WACC. Vốn chủ bằng giá trị doanh nghiệp cộng đúng một lần cầu nối tiền mặt − (vay ngắn hạn + vay dài hạn) − lợi ích cổ đông không kiểm soát.
2. Bán lẻ dùng FCFE, chiết khấu theo Ke. Cầu nối tiền và nợ luôn bằng 0. Cấm điều chỉnh ròng lần hai.
3. Ngân hàng dành cho Residual Income (RI) hoặc DDM, chiết khấu Ke, gắn với ROE và P/B. Cấm gọi FCFF, FCFE hoặc tính EBITDA cho ngân hàng.
4. Bất động sản mặc định P/B gắn với ROE, điều chỉnh RNAV tùy chọn và theo dõi đòn bẩy. Cấm dùng FCFF đều 5 năm hoặc đi nhờ plugin FCFE. Không thay số dự án bằng tổng hàng tồn kho.
5. Giao diện đọc tên nhà đầu tư và trọng tâm từ sector_playbooks.yaml ngay dưới tên doanh nghiệp. Không viết cứng vào Python giao diện. Kiểm thử phải đổi nội dung YAML thử nghiệm và kiểm tra cả kết quả hiển thị sau rerun.

P2 V2 đã được duyệt. Mở giao diện và hợp đồng phản biện V2. Cấm gọi nhầm registry V1. Luôn chạy test_philosophy_invariants.py cùng quality.py.

## Bổ sung trước P2 V2 • 23/12/2026

- Luật 3. Giữ cả bản kiểm toán ban đầu và bản hồi tố cùng kỳ, phạm vi, đơn vị, nguồn, trang và thời điểm công bố. Không dùng ngày tạo hay publicDate của dòng API làm bằng chứng cho ngày công bố bản hồi tố. Không dùng thông tin tương lai. Chưa xác định được phiên bản năm thì khóa đầu vào. Khi đã xác định số năm nhưng chưa phân bổ được phần điều chỉnh từng quý, gắn nhãn TTM tạm tính. VCB FY2025 khớp 9/9 với bản trình bày lại quý III/2026, chỉ là mẫu kiểm thử, không cho phép ngoại lệ theo mã. Không tự dồn chênh vào quý IV. Vốn và lợi nhuận phải cùng phạm vi cổ đông mẹ.
- Luật 4. Mặc định giá trị sổ sách điều chỉnh, đối chiếu P/B với ROE. Theo dõi bsa15, người mua trả trước ngắn hạn, nợ vay/vốn chủ và CFO. Chênh lệch quỹ đất có dấu, tỷ đồng, mặc định 0 khi chủ động chọn sổ sách. Chỉ cộng một lần, không cộng cả giá trị dự án. Thiếu thuyết minh không đồng nghĩa dự án bằng 0.
- Luật 5. Mỗi ô thủ công phải có nhãn tiếng Việt, đơn vị, giải thích và nguồn dưới ô. Chỉ dùng lại xác nhận cùng mã, chế độ, cặp số nguồn và kỳ nguồn, từ phiên xác nhận trở đi. Khi hai nguồn lệch trên 0,1%, chỉ xác nhận số cổ phiếu lưu hành có bằng chứng đúng ngày. Vốn điều lệ chia mệnh giá chỉ để đối chiếu. Trích xuất PDF phải có trang, nguồn và xác nhận của người dùng, không tự ghi đè dữ liệu.

## P0 V2 đã nghiệm thu có điều kiện • P2 đã đạt 182/182 trước tích hợp

- Bảo toàn 30 tệp Windows tại fixtures/v2_p0, gồm 28 phản hồi, manifest và checks. Kiểm tra fixtures/FREEZE_V2.json và SHA-256 trong v2_replay.py. Giữ nguyên HOLD lịch sử của lần chạy thô. Không cập nhật lại số chuẩn để ép bài thử đạt.
- VCB FY2025 có hai phiên bản. Công bố kiểm toán ngày 27/03/2026, công bố hồi tố ngày 30/10/2026. Không biết giờ thì chỉ dùng sau ngày công bố. Cấm dùng publicDate cũ 29/03 để lùi thời điểm bản hồi tố. Cấm thay nhãn mà giữ số phiên bản khác. Không dùng lại ảnh chụp cổ phiếu hiện tại khi định giá quá khứ.
- TTM ngân hàng V2.1 dùng mốc FY đúng phiên bản. VCB sau công bố hồi tố phải gắn tạm tính khi chưa thể phân bổ điều chỉnh cho các quý. Không coi các quý gốc là số hồi tố. Giữ kiểm chứng nghiêm ngặt riêng khi phát lại Cổng 2.
- Không lấy vốn điều lệ chia 10.000 đồng làm số cổ phiếu. Khi chênh trên 0,1%, khóa mọi giá trị trên mỗi cổ phiếu kể cả BVPS, chờ xác nhận rõ mã, phiên, nguồn, số nguyên dương. Không tự chọn một trong hai nguồn.
- RI, DDM và P/B ổn định dùng cùng ROE và Ke. Không coi ba kết quả trùng nhau là ba xác nhận độc lập. Không dùng tổng vốn chủ thay vốn mẹ trong ROE và BVPS. Với BĐS chỉ dùng tổng vốn chủ hợp nhất cho tỷ lệ nợ vay hợp nhất trên vốn chủ.

## Bàn giao V2 và No Comments

- Cấm tuyệt đối viết chú thích giải thích hoặc biện minh trong mã nguồn, gồm #, // và /* */. Không dùng chuỗi rỗng chức năng để lách luật. Viết tên rõ nghĩa và chuyển giải thích sang tài liệu. Không tắt quy tắc kiểm tra.
- Chạy python quality.py. Ruff kiểm tra ERA001, FIX, PGH004 và RUF100. no_comments.py từ chối mọi token COMMENT trong mã Python của dự án, kể cả cuối dòng. Ký tự màu CSS, toán tử chia nguyên và đường dẫn trong chuỗi không phải chú thích.
- Khóa widget theo mã. Không thay ROE thực tế trong BCTC khi kéo thanh trượt. Biên lãi thuần NIM phải ghi rõ nếu ước tính. Không suy ra phiên bản quý từ publicDate. Không áp ngưỡng sàng lọc FCFF cho ngân hàng.
- AI phản biện chỉ được chọn mã cảnh báo có bằng chứng và hướng thử ROE từ danh sách đóng. Cấm gửi khóa, chứng từ xác nhận, lịch sử hoặc dữ liệu tài khoản. Mất mạng hoặc sai dữ liệu chuyển quant_only.
- Không đóng gói .env, hose.sqlite3 hay môi trường .venv. Giữ tương thích snapshots V1, lưu rõ xác nhận thủ công và kỳ dùng thực tế. Playwright phải kiểm tra HPG, MWG, VCB, NLG, MBB, KDH, gồm chuyển mã, sửa giả định, khóa số cổ phiếu và lưu SQLite tạm.

## V2.1
- TTM mặc định cho cả bốn ngành. Hiển thị bên trái, FY bên phải. Lưu hai kỳ trong detail.comparison của cùng snapshot. Giữ nguyên bản ghi cũ, không tự tạo kỳ còn thiếu.
- Tách mẫu và trực tuyến. Chỉ thêm bảng share_confirmations. Không đổi xác nhận cũ thành chứng từ mới. Hủy hiệu lực nếu cặp số hoặc kỳ nguồn thay đổi.
- Giữ 24 tệp bổ sung theo fixtures/V21.json. Mẫu ACB và GVR dùng trích thuyết minh đối chiếu Vietstock. Không dùng ngoại lệ mẫu cho dữ liệu trực tuyến.
- Tin sau chốt sổ tối đa 90 ngày theo phiên giá. Chỉ cho AI chọn mã số từ tiêu đề, trích nguyên văn kèm nguồn, không ghi vào giả định.
- Bảo toàn 33 ca bất biến. Kiểm tra mở lại ứng dụng cho TCB, MBB, KDH. Không đóng gói nếu python quality.py chưa đạt ở cả thư mục nguồn và bản giải nén.

## V2.1 · Đề xuất thanh trượt 23/12/2026

- Giữ nguyên SHA của V21.json, thêm AUTO.json cho NKG và chuỗi giá. Dùng adClose để tính Beta, giữ nguyên giá chưa điều chỉnh cho vốn hóa. Không ghép qua tuần nghỉ hay mốc lỗi. Dưới 80 cặp hợp lệ phải báo thiếu Beta.
- Rf 4,48%, ERP 6,50%, Beta co về 1. Chặn đề xuất cơ sở Ke 9,5–22%, WACC 8–20%, g từ −2% tới 12%. Hiện số thô và số đề xuất. Không sửa lõi chiết khấu hoặc các kịch bản cũ để ép kết quả.
- Biên EBIT và biên LNST mẹ hồi quy 50%. ROE ngân hàng 0%, BĐS 50%. Giữ nguyên số chỉnh tay theo nguồn và mã cho đến khi người dùng đặt lại. Lưu khóa manual trong cache SQLite hiện có. Không gửi cấu hình cá nhân cho AI.
- Dòng quan sát TTM không dương chỉ bật thêm thẻ giữa chu kỳ. Thay toàn bộ Δ biên bằng chênh lệch từ TTM đến trung vị 5 năm một lần. Không trừ lặp CAPEX duy trì, không ép vốn chủ dương và không ghi đè cột chính.
- Kiểm thử NKG trên Chromium gồm giá trị tham chiếu, đường dẫn biểu đồ, chỉnh tay, tải lại và đặt lại. Chạy quality.py trên cả nguồn và gói tách sạch.

## V3 · Cổng 2 độc lập

- Giữ nguyên V2.1 và các mốc cũ. Các nhánh BROKER, INSURER, INFRA, TECH, BUILD có hợp đồng riêng trong engines/v3_registry.py. Giao diện được mở khóa từ Cổng 3 V3.
- Khóa bộ Windows bằng SHA-256 trong v3_data.py. Cấm tái tạo chuẩn từ mã đang thử. fixtures/v3/audit.csv lưu đối chiếu FY2025 theo VND và trang PDF. Chỉ dùng trường chuyên ngành đúng mẫu. Không coi bsa70 là dự phòng nghiệp vụ của BVH hoặc bss215 là dư nợ margin thuần của SSI.
- Chứng khoán dùng lợi nhuận mẹ và bình quân vốn mẹ đầu/cuối từng năm trong 5 năm liên tiếp. Chiết khấu RI bằng Ke. Bảo hiểm dùng DDM và P/B riêng, không suy D1 từ ngày sự kiện hoặc tổng chi tiền hợp nhất.
- FCFF dùng WACC và cầu nối đúng một lần. FCFE hợp nhất dùng Ke, không cộng tiền hoặc trừ nợ lần nữa. Hạ tầng đối chiếu cổ tức ổn định khi có giả định D1. Xây dựng kiểm tra phải thu khách hàng và CFO/LNST. CTD kết năm tháng 6. Không dùng số năm dương lịch làm năm tài chính CTD.
- Giữ quy tắc 2/3 của Cổng 2 khi tái hiện bộ dữ liệu gốc. Trực tuyến dùng quy tắc năm nguồn ở cuối tài liệu.
- CafeF chỉ đưa KlcpLuuHanh vào đối chiếu cổ phiếu. Room, giao dịch ngoại, thời gian header và lịch cổ tức là thông tin tham khảo. Lỗi hay ngày sự kiện không chặn hoặc điều chỉnh số học.

## V3 · Cổng 3

- Dùng MarketFeed và danh mục cổ phiếu đang giao dịch theo sàn. Không suy sàn từ mã mẫu. Định tuyến theo ICB và ngoại lệ được kiểm chứng, giữ riêng BROKER và INSURER, TECH và BUILD. Không gán mô hình mặc định khi thiếu ngành. Giữ giá sàn lọc 10.000 đ. Cảnh báo UPCOM, giá cũ và thanh khoản thấp.
- Không trộn mẫu lịch sử với hồ sơ hiện tại. Lưu bằng chứng vào share_votes và trạng thái hiệu lực vào share_state.
- Chỉ đưa KLCP lưu hành CafeF vào trọng tài. Cấm lấy EPS, P/E, vốn hóa và ngày sự kiện làm đầu vào. CTD không dùng bảng năm lịch ở bộ lọc hoặc thẻ FY. Không gắn nhãn DDM minh họa là FCFF.
- Windows giữ SQLite cũ. Cloud chỉ chia sẻ cache dữ liệu công khai. Khóa tạm, lịch sử, giả định và xác nhận thuộc riêng phiên. Không đưa khóa vào log, SQLite, bản xuất, mã hoặc Git. Xác thực toàn bộ JSON rồi mới nạp trong một giao dịch.
- Playwright phải kiểm tra cả 7 nhóm, từng nhánh mới và cả 3 sàn, link biểu đồ đúng sàn ở đáy FY, nút lưu sau đặt lại, xuất và nạp không nhân đôi. Chạy quality.py trên nguồn và bản giải nén. Không sửa mốc cũ để làm test xanh.

## Universal Formal Verification và trọng tài trực tuyến

- Quy tắc hiện hành ưu tiên hơn các mốc lịch sử. Mọi ngành và cả ba sàn dùng share_sources.consensus. Mỗi nhà cung cấp VNDIRECT, Vietstock, CafeF, Vietcap, Simplize có tối đa một phiếu tươi, cùng mã. Chỉ chấp nhận số nguyên dương. Bỏ qua lỗi mạng và n/a. Không suy số từ vốn hóa hay EPS. bsa80 chia 10.000 chỉ gợi ý, không bỏ phiếu.
- Yêu cầu ít nhất hai nguồn và mọi cặp trong nhóm phải thỏa 1.000 × chênh lệch < số nhỏ hơn. Ưu tiên nhóm có số mới khớp đúng phát hành trong 90 ngày, sau đó nhóm đông nhất, rồi mức trùng chính xác. Hiển thị cảnh báo nếu có nhiều nhóm. Không dùng sự kiện để tạo số thiếu. Đồng thuận mới thay số tay. Thiếu đồng thuận không tự lấy một nguồn hoặc cache cũ.
- Theo dõi độ phủ ICB qua kiểm toán. Không ép ngành lạ vào FCFF. Giữ nguyên kiểm thử lịch sử và bổ sung ca cho mọi nhánh mới. SOTP chỉ cộng một lần phần ròng thuộc mẹ. Nợ thuê đã nằm trong nợ vay thì không trừ thêm. Không ngoại suy FCFF chuẩn hóa không dương.
- Không đưa mật khẩu, hash mật khẩu hoặc token vào URL, lịch sử, log, mã nguồn. Đổi mật khẩu phải làm mất hiệu lực phiên và cookie cũ. Kiểm thử thiết bị mới, tải lại, đăng xuất, cookie giả, hết hạn và đổi khóa.
- Khi thay đổi công thức phải cập nhật chứng minh SymPy, nêu giả thiết và kiểm tra triển khai bằng Hypothesis tối thiểu 500 tổ hợp cho từng nhánh. Kiểm tra cả miền bị cấm. RI và DDM chỉ đồng nhất với cùng ROE, tăng trưởng, Ke và diễn biến vốn sạch. DCF tăng theo g khi dòng cơ sở dương và các tham số khác cố định trong miền hợp lệ.
- Chạy python quality.py trên mã nguồn và bản sạch. Kiểm tra Chromium với sáu mẫu coverage, biểu mẫu năm nguồn và cookie. Kiểm thử lấy mẫu không thay thế chứng minh đại số, không chứng minh chất lượng dữ liệu hay lợi nhuận tương lai.

## Lấp chỗ trống theo từng trường

- Hồ sơ trực tuyến của mọi ngành và sàn xét lần lượt Vietcap → VNDIRECT → Simplize → Vietstock → CafeF cho từng trường hợp lệ, đúng mã, đúng kỳ và đúng đơn vị. Bỏ qua rỗng, n/a, lỗi 403/503. Giữ số 0 hợp lệ của room và giao dịch ngoại. Lưu nguồn từng trường. Không dùng phân ngành khác thay ICB.
- Giá cần hai nguồn cùng phiên, đóng cửa nằm trong khoảng thấp nhất đến cao nhất. Không bỏ qua mâu thuẫn. Chỉ ghép lịch sử giá điều chỉnh khi kiểm tra được cùng cơ sở. Không dùng giá tức thời thiếu ngày làm giá đóng cửa.
- IS, BS, CF trực tuyến là một bộ cùng nhà cung cấp, có năm chung hợp lệ. Chuyển cả bộ từ Vietcap sang VNDIRECT rồi CafeF. Không trộn bảng hay điền chỉ tiêu lẻ giữa các nguồn.
- Cổ phiếu vẫn phải có hai phiếu độc lập. Ưu tiên nhóm khớp tổng lưu hành được thuyết minh gồm phổ thông và ưu đãi khi công bố đã có hiệu lực. Không coi tài liệu là một phiếu, không chọn số lớn nhất theo cảm tính. Kiểm tra lại khi có phát hành hay chuyển đổi. Giữ nguyên mẫu Windows cũ.

## Sau kiểm toán 71 mã · ưu tiên hơn quy tắc lịch sử

1. Ghép giá và lịch sử điều chỉnh theo mã và phiên, độc lập với đổi nhãn sàn. Giữ nguyên kiểm tra trùng, phiên có giao dịch, hai nguồn, đơn vị và khoảng giá. Sàn danh mục dùng cho lọc và đường dẫn.
2. DDM thay thế chỉ được làm Cơ sở cho INFRA khi FCFF không dương, D1 dương, tỷ lệ chọn và trung vị chi trả trong 5 FY đạt 20–100%, ít nhất ba năm trong khoảng này. Nếu không, chỉ ghi tham chiếu, không sinh kịch bản, lưu giá chính, so giá hay tính tăng trưởng từ DDM đó. Không đổi luật bảo hiểm.
3. FCFF sản xuất cộng một lần bsa2 và bsa5, trừ nợ và NCI. Loại bsa5 đầu và cuối kỳ khỏi vốn đầu tư, tính nhất quán ROIC và g. Không cộng thêm tài khoản con. Thiếu phải nêu rõ. Bán lẻ giữ cầu nối 0.
4. TTM quý III năm lịch có doanh thu bình quân quý lệch ít nhất 30% và CFO/doanh thu lệch ít nhất 15 điểm phần trăm so với quý IV trước thì cảnh báo phạm vi hợp nhất. Không tự viết lại số kế toán.
5. HOLDING luôn lấy P/B lớn hơn giữa P/B theo ROE và trung vị P/B 5 năm hợp lệ từ VNDIRECT. Thiếu lịch sử thì dùng P/B theo ROE và cảnh báo. Cùng kỳ, giữ nguyên giá nền khi nhập SOTP dương, âm hoặc bằng 0. Chỉ cộng một lần phần chênh lệch ròng theo tỷ đồng × 10⁹ trước khi chia cho số cổ phiếu. Kiểm thử mức tăng từng cổ phiếu và cảnh báo tránh tính trùng.
6. Mọi nhánh dùng cùng khung kiểm chứng ngay sau cặp TTM và FY. Chỉ trình bày công thức thực dùng. Ghi nhớ thiết bị bằng chứng thực đã ký. Tham số auth chỉ chứa SHA-256 của nonce công khai, không đủ để đăng nhập. Kiểm thử F5, mất cookie, chép URL sang thiết bị mới, đổi mật khẩu và đăng xuất.

Giữ nguyên ZIP, hash 36 ca cũ và bản phản biện cũ. Khi tái hiện hợp đồng trước bsa5 phải kiểm tra song song chênh lệch chính xác trên đường tính mới. Replay cũ phải từ chối đầu vào đã thay đổi.
