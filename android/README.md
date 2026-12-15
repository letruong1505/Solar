# SolarDesign – Android

- `engine/`: lõi tính toán + xuất BOM bằng Kotlin thuần (JVM). Port từ bản Python và được kiểm tra khớp từng dòng
  với BOM của Python qua `engine/src/test/resources/golden/`.
- `app/`: giao diện Jetpack Compose (nhập dự án → kết quả/BOM → nhập đơn giá → chia sẻ XLSX/CSV/MD).

## Chạy test lõi (không cần Android SDK)
```bash
cd android && gradle :engine:test
```

## Build app
Mở thư mục `android/` bằng Android Studio (Ladybug+), để Studio tạo `local.properties` (sdk.dir), rồi Run.
Module `:app` chỉ được nạp khi tìm thấy Android SDK.

## Cập nhật golden khi đổi logic Python
```bash
python -m solardesign design examples/house_10kwp.json -o /tmp/g -f json
cp /tmp/g/house_10kwp_bom.json android/engine/src/test/resources/golden/
```

## Khí hậu theo toạ độ
App tự lấy PSH và nhiệt độ cực trị tại toạ độ nhà từ NASA POWER (cần internet, quyền `INTERNET`; cache trong bộ nhớ đệm
của app). Có thể chuyển sang "Nhập tay". Phần phân tích (`ClimateService.parseDaily`) được kiểm tra bằng dữ liệu NASA thật đã lưu
trong `engine/src/test/resources/golden/`; lệnh gọi mạng thật chưa được chạy trên thiết bị Android.

## Claude phân tích bản vẽ (kết nối máy chủ)

Nút **"✨ Claude phân tích bản vẽ & đề xuất phương án"** ở màn hình đầu mở luồng: đính kèm bản vẽ → tiến trình → duyệt phương án → bộ hồ sơ (zip, chia sẻ qua Zalo/email).

- Máy chủ: chạy `python -m solardesign serve --equipment thiet-bi.xlsx` (xem README gốc). Trong app, nút **Máy chủ** để nhập URL + token. Khoá API Claude và bảng giá chỉ nằm trên máy chủ.
- Emulator: dùng `http://10.0.2.2:8787` (HTTP chỉ được phép cho 10.0.2.2/localhost, xem `network_security.xml`). Máy thật: dùng HTTPS.
- Phần mạng/logic nằm trong `:engine` (`ServerClient`, `AnalysisRunner`) và đã có test chạy được không cần Android SDK, gồm test tích hợp với máy chủ Python thật:
  `python tests/fake_server.py 8799 &` rồi `SOLAR_SERVER_URL=http://127.0.0.1:8799 gradle :engine:test`.
- Màn hình Compose (`ClaudeViewModel.kt`, `ClaudeUi.kt`) **chưa được biên dịch** (container không có Android SDK) — mở bằng Android Studio và sửa lỗi nhỏ nếu có.
- Token lưu trong SharedPreferences thường; nếu cần bảo mật hơn hãy chuyển sang EncryptedSharedPreferences.
