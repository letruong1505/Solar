# SolarDesign

Phần mềm thiết kế hệ thống điện mặt trời **hoà lưới (on-grid)** và **xuất BOM** (XLSX / CSV / JSON / Markdown).
Không phụ thuộc thư viện ngoài (chỉ cần `openpyxl` nếu xuất XLSX).

## Dùng nhanh

```bash
pip install -e ".[dev]"
solardesign init > myproject.json         # file project mẫu
solardesign catalog                       # xem pin/inverter trong catalog
solardesign design examples/house_10kwp.json -o out -f xlsx csv md json
solardesign climate 10.78 106.70                 # PSH + nhiệt độ cực trị theo toạ độ (NASA POWER)
solardesign design examples/house_auto_climate.json   # chỉ cần toạ độ, khí hậu tự lấy
solardesign report examples/house_auto_climate.json -o out   # báo cáo kỹ thuật HTML + PDF
solardesign sun examples/house_hcm_solar.json   # góc mặt trời + hướng/góc nghiêng
pytest
```

## Phần mềm tính gì?

1. **String sizing**: Voc lạnh (Tmin) ≤ Vdc max; Vmp nóng (Tmax + 30°C) ≥ MPPT min; Vmp lạnh ≤ MPPT max.
2. **Số inverter & phân bổ string/MPPT**: kiểm tra số string/MPPT, Isc/MPPT, DC/AC ratio. Tự chọn inverter nếu bạn không chỉ định.
3. **Cáp DC/AC**: chọn tiết diện theo dòng (1.25×) và sụt áp.
4. **Bảo vệ**: SPD DC/AC, cầu chì string (khi ≥3 string song song), MCB/MCCB, RCD, cách ly DC.
5. **Giá đỡ**: ray, nối ray, móc/chân L/khung tam giác, kẹp giữa/biên theo bố trí hàng.
6. **Toạ độ, hướng & góc mặt trời** (`site.lat/lon`, `array.tilt_deg/azimuth_deg`): độ cao/phương vị mặt trời theo giờ,
   giờ mọc/lặn, độ dài ngày, hạ chí/đông chí/xuân phân; góc nghiêng tối ưu; hệ số hướng/góc nghiêng hiệu chỉnh sản lượng;
   khoảng cách giữa các hàng trên mái bằng (không che bóng 9h–15h ngày đông chí). Bỏ trống toạ độ → không hiệu chỉnh.
   Góc phương vị: 0°=Bắc, 90°=Đông, 180°=Nam, 270°=Tây. `tilt_deg`/`azimuth_deg` bỏ trống → tự chọn tối ưu.
7. **Khí hậu theo toạ độ** (`site.psh`, `site.tmin_c`, `site.tmax_c` bỏ trống → tự lấy): PSH theo tháng/năm trên mặt
   phẳng ngang và nhiệt độ cực trị 20 năm từ NASA POWER (miễn phí, không cần API key). Tmin/Tmax thiết kế = cực trị ±2°C.
   Cần internet ở lần đầu; kết quả cache ở `~/.cache/solardesign` (đổi bằng biến `SOLARDESIGN_CACHE`).
   Giá trị nhập tay luôn được ưu tiên. Sản lượng có thêm bảng theo tháng. Toạ độ nhà được gửi tới NASA POWER để tra cứu.
8. **Báo cáo kỹ thuật** (`solardesign report project.json`): HTML tự chứa + PDF (A4, ~5 trang) gồm vị trí & hướng, khí hậu,
   quỹ đạo mặt trời, thiết kế điện kèm bảng kiểm tra ĐẠT/KHÔNG ĐẠT (Voc lạnh, Vmp nóng/lạnh, Isc/MPPT, DC/AC, sụt áp),
   sản lượng theo tháng, BOM, giả định. PDF cần Chrome/Chromium (đặt `CHROME_BIN` nếu ở chỗ khác); không có thì vẫn có HTML
   (mở bằng trình duyệt → In → Lưu PDF). Mẫu: `docs/sample/`.
9. **BOM** theo nhóm hạng mục + sản lượng ước tính (kWp × PSH(mặt ngang) × 365 × PR × hệ số hướng/góc nghiêng).
   Hệ số hướng dùng mô hình bầu trời quang để so sánh TƯƠNG ĐỐI giữa các hướng; chưa xét bóng che thực tế.

## Catalog & giá

`solardesign/data/catalog.json` là dữ liệu **mẫu (generic)**. Dùng `--catalog my.json` với datasheet/giá thật.
Giá để `null` → BOM vẫn xuất, cột giá để trống (XLSX có sẵn công thức, nhập giá là tự tính tổng).
Mục `bos` cho phép ghi đè mô tả/giá vật tư phụ theo khoá, ví dụ `"mc4"`, `"rail"`, `"ac_breaker_2P_50"`.

## Lưu ý

Đây là công cụ hỗ trợ thiết kế sơ bộ/lập dự toán. Dòng cho phép của cáp, tải gió/kết cấu mái, nối đất và
yêu cầu đấu nối cần được kỹ sư kiểm tra theo TCVN/IEC và quy định của đơn vị điện lực.

## Hướng phát triển

Giao diện web (nhập mái, vẽ layout), tính bóng che & sản lượng theo giờ (PVGIS), hệ hybrid/lưu trữ,
sơ đồ một sợi (SLD) tự động, nhập catalog từ Excel, báo giá PDF.
