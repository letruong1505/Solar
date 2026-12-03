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
