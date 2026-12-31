# HOSE V3 · Định giá cổ phiếu Việt Nam

Định giá theo ngành trên HOSE, HNX và UPCOM. Sau khi đăng nhập sẽ thấy mẫu HPG để dùng thử ngay cả khi thiếu key. Chọn **Trực tuyến** ở thanh bên để tra mã ngoài bộ mẫu. Chọn **Bộ lọc 3 sàn** rồi chọn từng sàn để quét. Dữ liệu do các nguồn công khai cung cấp có thể chậm, đổi cấu trúc hoặc bị giới hạn IP.

## Mật khẩu bắt buộc

1. Trên [Community Cloud](https://share.streamlit.io/), mở ứng dụng → Settings → Secrets. Thêm một dòng ở đầu tệp, trước mọi mục có dấu ngoặc vuông. Thay phần giữa hai dấu nháy bằng mật khẩu ngẫu nhiên dài do bạn tự tạo trong trình quản lý mật khẩu.

   ```toml
   APP_PASSWORD = ""
   ```

2. Bấm Save. Đổi mật khẩu cũng tại đây. Nếu chưa có giá trị, ứng dụng khóa trước khi đọc dữ liệu. Khi máy chủ nhận giá trị mới, phiên cũ bị thu hồi ở lần chạy kế tiếp, có kiểm tra định kỳ 10 giây khi trang đang hoạt động. Trình duyệt ngủ hoặc mất kết nối có thể vẫn hiển thị nội dung đã tải. Xuất lịch sử trước khi đổi mật khẩu.
3. Trên Windows, thêm cùng biến vào tệp .env cạnh app.py. Ưu tiên Secrets, sau đó biến môi trường và .env. Không đưa mật khẩu vào Git, ảnh chụp hoặc tin nhắn. Chỉ giữ quyền sửa ứng dụng, Secrets và nhánh triển khai cho người quản trị tin cậy.

Đây là mật khẩu dùng chung. Người biết mật khẩu có thể chia sẻ lại. Không có chức năng đổi mật khẩu trong giao diện. Năm lần sai liên tiếp sẽ khóa đăng nhập mới 60 giây trên cùng tiến trình, kể cả khi tải lại trang. Khóa có thể ảnh hưởng người khác và không đồng bộ giữa các máy chủ. Cổng chỉ bảo vệ ứng dụng, mã và dữ liệu mẫu trong kho công khai vẫn đọc được.

[Xem bảng kiểm tra 15 mã và nguồn giả định](AUDIT_V3.md).

## Windows

1. Cài Python 3.12 64-bit từ [python.org](https://www.python.org/downloads/windows/) và bật Python Launcher. Giải nén vào thư mục riêng có quyền ghi. Dừng ứng dụng cũ. Nếu nâng cấp, sao lưu rồi sao chép riêng `.env` và `hose.sqlite3` từ bản cũ sang cạnh `app.py`. Không sao chép môi trường ảo. Không dùng thư mục chứa dữ liệu cá nhân để tạo kho Git.
2. Bấm đúp `run_windows.bat`. Lần đầu cần mạng để tạo môi trường và cài thư viện. Chờ trình duyệt mở địa chỉ cục bộ. Giữ cửa sổ lệnh trong lúc dùng và nhấn Ctrl+C để dừng. Muốn mở lại chỉ cần bấm đúp tệp trên.
3. Thử HPG, SSI, CTD, PVS và ACV. Lưu một lần rồi mở Lịch sử, chọn đúng nguồn. Windows giữ lịch sử trong SQLite. Bảng share_votes được tạo bổ sung khi có xác nhận, không xóa bảng snapshots cũ. Để quay lui, dùng thư mục và bản sao lưu cũ.

Có thể chạy thủ công bằng PowerShell tại thư mục chứa app.py.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

## GitHub và Streamlit Community Cloud trong 3 bước

1. **Chuẩn bị kho sạch.** Giải nén lại gói bàn giao vào thư mục mới. Tạo một kho trống trên [GitHub](https://github.com/new). Nên để riêng tư cho đến khi xác minh quyền chia sẻ dữ liệu mẫu. Không chạy ứng dụng hoặc chép khóa, SQLite, JSON cá nhân vào thư mục này. Giữ các tệp ẩn, fixtures, sample, schemas và replay. Tại PowerShell trong thư mục mới, thực hiện các lệnh sau và kiểm tra danh sách trước khi commit.

   ```powershell
   git init -b main
   git add .
   git status --short
   git check-ignore .env hose.sqlite3 .streamlit/secrets.toml .venv/test
   ```

2. **Đẩy mã đã kiểm tra.** Thay đường dẫn mẫu bằng URL kho của bạn. Không dùng git add -f hoặc tải cả thư mục cá nhân bằng giao diện web. Nếu Git từng theo dõi khóa thật, cần thu hồi khóa đó. Tệp .gitignore không xóa lịch sử Git.

   ```powershell
   git commit -m "HOSE V3"
   git remote add origin https://github.com/TAI_KHOAN/TEN_KHO.git
   git push -u origin main
   ```

3. **Triển khai.** Đăng nhập [Community Cloud](https://share.streamlit.io/), kết nối GitHub, chọn Create app, kho đã tạo, nhánh main và tệp app.py ở gốc. Trong Advanced settings chọn Python 3.12, đặt APP_PASSWORD trong Secrets và để trống khóa AI nếu từng người tự nhập. Không đặt HOSE_DB hoặc HOSE_DEPLOYMENT=local trên máy chủ nhiều người dùng. Chọn Deploy, kiểm tra quyền chia sẻ của ứng dụng rồi thử bằng hai cửa sổ trình duyệt độc lập. Xem [hướng dẫn chính thức](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy). Tài nguyên miễn phí có giới hạn. Hãy kiểm tra thêm việc truy cập các nguồn giá từ IP máy chủ triển khai.

## Khóa AI và dữ liệu cá nhân

- Từng cổng ưu tiên khóa tạm của phiên, sau đó Streamlit Secrets, biến môi trường và .env. Có thể bỏ trống toàn bộ. Dùng GEMINI_API_KEY, OPENROUTER_API_KEY hoặc LLMAPI_KEY. Chỉ dùng tài khoản có hạn mức miễn phí phù hợp. Kiểm tra kết nối sẽ gọi các cổng có khóa. LLMAPI dùng dịch vụ nội bộ tại 127.0.0.1 cổng 3001, không kết nối tới máy của khách truy cập Cloud.
- Trên trang chia sẻ, để trống khóa chủ để tránh dùng chung hạn mức. Chỉ nhập khóa trên máy chủ tin cậy. Khóa đi qua máy chủ ứng dụng đến nhà cung cấp. Chọn Xóa khóa tạm sau khi dùng. Lõi Python hoạt động độc lập. AI phản biện giữ phạm vi bốn ngành V1/V2. Các nhánh V3 dùng chỉ số và cảnh báo định lượng.
- Trên Cloud, mỗi phiên có SQLite tạm riêng. Chỉ cache dữ liệu thị trường công khai dùng chung. Trước khi tải lại trang hoặc đóng phiên, vào **Lịch sử → Xuất lịch sử (.json)**. Trong phiên mới, chọn tệp rồi bấm **Nạp lại lịch sử (.json)**. Chọn đúng nguồn để xem. Ứng dụng kiểm tra toàn bộ tệp trước khi nạp và bỏ qua bản trùng. Tệp gồm các phân tích đã lưu của cả hai nguồn, gồm giả định, tin và dấu vết nguồn. Không khôi phục cache, trạng thái đang sửa, khóa hay bảng xác nhận tự động. Giới hạn nạp 20 MB và 5.000 bản ghi. Giữ bản xuất ở nơi riêng tư.
- Windows mặc định dùng tệp cục bộ. Linux mặc định chạy chế độ Cloud nếu không đặt HOSE_DB. Chỉ đặt HOSE_DEPLOYMENT=local khi một người dùng riêng.

## Đọc kết quả

| Nhóm | Phương pháp | Mã thử |
|---|---|---|
| Sản xuất | FCFF, WACC | HPG, VEA |
| Bán lẻ | FCFE, Ke | MWG |
| Ngân hàng | Thu nhập thặng dư, cổ tức và P/B | VCB |
| Bất động sản | P/B và điều chỉnh đất ròng | NLG, IDC |
| Chứng khoán và bảo hiểm | Chứng khoán dùng RI và P/B theo ROE chu kỳ. Bảo hiểm dùng DDM và P/B | SSI, SHS, BVH |
| Hạ tầng, điện, nước, vận tải | FCFF dài hạn và cổ tức giả định | GMD, REE, PVS, ACV |
| Đa ngành và quản lý đầu tư | P/B trên vốn mẹ theo ROE 5 năm và SOTP | VIC, MSN, GEX |
| Công nghệ và xây dựng | Công nghệ dùng FCFF và đối chiếu FCFE. Xây dựng kiểm tra phải thu, CFO/LNST | FPT, CTD |

- Danh mục mẫu ngày 26/12/2026 có 1.515 mã. Cả 1.515 mã có tuyến ngành sau cập nhật. HVX dùng ngoại lệ xi măng do thiếu ICB. MCH trong danh mục này thuộc HOSE. Có tuyến chưa bảo đảm đủ số liệu định giá. Bộ mẫu chi tiết gồm 14 mã cũ và 11 mã bổ sung. Bộ lọc mẫu HOSE giữ mốc gốc. Khi dùng trực tuyến, ứng dụng đọc lại danh mục và sàn.
- Thanh khoản mặc định tối thiểu 5 tỷ đồng khớp lệnh theo trung vị 20 phiên, giá tối thiểu 10.000 đồng. Xem ngày khớp thực và cảnh báo UPCOM. TradingView nằm trong thẻ FY và có thể yêu cầu quyền truy cập dữ liệu riêng.
- Trực tuyến dùng VNDIRECT, Vietstock, CafeF, Vietcap và Simplize. Hai nguồn lệch dưới 0,1% có thể tự mở khóa. Đối chiếu thêm thông báo tăng vốn nếu nhiều nhóm cùng khớp. Vốn góp chia mệnh giá chỉ tham khảo.
- TTM là mặc định. FY của CTD bị khóa tới khi có số cùng niên độ 30/06. Khi dòng tiền hạ tầng không dương như mẫu PVS, ACV, DDM chỉ minh họa khi có giả định chi trả dương. Nếu tỷ lệ sau làm tròn bằng 0 và FCFF không dương thì khóa định giá. Đây không phải cổ tức được công bố. Mẫu VEA có thể khóa vì lợi nhuận hoạt động không dương. Dữ liệu CafeF về room, giao dịch ngoại và sự kiện chỉ để tham khảo.
- Nút lưu nằm ngay dưới nút đặt lại giả định khi kỳ được chọn đủ dữ liệu. Nhánh mới lưu giá trị cơ sở và mô hình kiểm tra chéo. Kết quả phụ thuộc giả định và chất lượng dữ liệu.

## Kiểm thử

Dùng môi trường riêng, không đặt khóa thật. Lần đầu cần mạng để cài trình duyệt. Sau đó bộ kiểm thử dùng dữ liệu đóng băng và máy chủ nội bộ.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe quality.py
```

Khi đăng nhập trên máy dùng chung, bỏ chọn ghi nhớ và đăng xuất trước khi rời máy. Cookie được ký, không truyền qua đường dẫn. Xem [cẩm nang](HuongDan_BaoTri.md) để kiểm tra nguồn, xử lý xung đột, thay mật khẩu và chạy SymPy, Hypothesis cùng Playwright.

## Nhật ký giao dịch riêng

Sau khi đăng nhập, chọn **Nhật ký giao dịch**. Xem [cấu hình mật khẩu riêng, kho PostgreSQL và phục hồi ảnh](HuongDan_BaoTri.md#nhật-ký-giao-dịch-cá-nhân). Thiếu mật khẩu riêng thì nhật ký khóa. Khi chưa có PostgreSQL chỉ nên dùng thử và xuất bản sao trong phiên.
