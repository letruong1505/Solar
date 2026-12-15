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

## Claude phân tích bản vẽ → phương án & bố trí

Phương án kỹ thuật và bố trí do **Claude** đề xuất từ toạ độ, hướng mái, bản vẽ/ảnh đính kèm; phần mềm không tự quyết.
Phần mềm chỉ (1) cho Claude chọn thiết bị **trong danh mục của anh**, (2) kiểm tra lại bằng tính toán (dải string, Voc lạnh, MPPT, dòng, sụt áp) và từ chối nếu Claude bịa thiết bị hoặc cấu hình string sai, (3) dựng 3D, hồ sơ, báo giá.

```bash
# 1) Tạo file mẫu nhập thiết bị + giá (Excel), điền xong lưu lại
python -m solardesign equipment-template -o thiet-bi.xlsx

# 2) Claude phân tích (cần ANTHROPIC_API_KEY hoặc `ant auth login`)
python -m solardesign analyze examples/an_house_bac.json --equipment thiet-bi.xlsx \
    --attach mat-bang-mai.pdf mat-cat.jpg --notes "Đặt thiết bị ở sân giặt" -o project_ai.json

# 3) Kỹ sư xem project_ai.json (meta.ai: tóm tắt, câu hỏi, cảnh báo) rồi xuất hồ sơ
python -m solardesign package project_ai.json --equipment thiet-bi.xlsx --quote equipment -o out/
```

- `--quote equipment`: báo giá **chỉ thiết bị** = giá trong file thiết bị × số lượng do thiết kế xác định, **chưa gồm vật tư phụ**. Thiết bị chưa nhập giá bị đánh dấu `*`. `--quote pricebook` giữ báo giá trọn gói theo bảng giá Nam Linh.
- **Dữ liệu gửi cho Claude:** toạ độ, hướng, ghi chú, thông số thiết bị (**không có giá**), các file đính kèm. Không gửi tên/SĐT khách. Bản vẽ có thể chứa thông tin khách: chỉ đính kèm khi chấp nhận gửi lên API của Anthropic.
- Đính kèm: PDF hoặc PNG/JPG/WEBP (CAD hãy xuất PDF), tổng ≤ ~28 MB.
- Mô hình: `claude-opus-5-5` (đổi bằng `SOLARDESIGN_MODEL`).

**Máy chủ cho app:** `SOLARDESIGN_TOKEN=... python -m solardesign serve --equipment thiet-bi.xlsx --host 0.0.0.0 --port 8787` (nên đặt sau HTTPS).
App gọi `POST /api/analyze` (thông số + bản vẽ base64 → đề xuất) và `POST /api/package` (project → file zip hồ sơ). Khoá API và bảng giá nằm trên máy chủ, không nằm trong app.

## Bộ hồ sơ khách hàng (`package`)

```bash
python -m solardesign package examples/an_house_bac.json -o out/an_house
```

Sinh ra một thư mục gồm:

| File | Nội dung |
|---|---|
| `01-Ho-so-ky-thuat.pdf` | Hồ sơ phương án: bìa, thông tin công trình, 2 phương án + so sánh + sản lượng tháng, thông số thiết bị, pháp lý & tiến độ, chữ ký |
| `02-3D-Bo-tri-Pin-Inverter-PCCC.html` | Mô phỏng 3D phòng thiết bị: inverter, pin, tủ AC/DC + CT, vùng trống PCCC. Có nút bật/tắt pin lưu trữ |
| `03-3D-Pin-tren-mai.html` | Mô phỏng 3D mái + tấm pin + la bàn hướng mái; kéo thanh giờ/tháng để xem mặt trời và bóng |
| `04-Bao-gia.html` (+ `.pdf`, `.xlsx` mỗi phương án) | Báo giá, tick **Pin lưu trữ** để đổi giá; "Bằng chữ" tự sinh |
| `index.html` | Trang chủ dẫn tới 4 mục trên |

Hai file 3D là HTML tự chứa (three.js nhúng sẵn, chạy offline), xoay bằng một ngón tay, chụm hai ngón để zoom.

Mục cần có trong project JSON: `customer`, `building`, `room`, `variants` (storage / no_storage), `economics`, `meta`
(xem `examples/an_house_bac.json`). Bảng giá ở `solardesign/data/pricebook_namlinh.json`, nội dung pháp lý/PCCC ở
`solardesign/data/templates/legal_vn.json` — **sửa trực tiếp hai file này**.

**Cần rà soát trước khi gửi khách:** dòng giá có `verified: false` (hiện là giá giả định cho phương án không lưu trữ: inverter on-grid 5K,
khung giàn, tủ điện) và danh mục căn cứ pháp lý (lấy theo hồ sơ mẫu, chưa kiểm chứng). Catalog thiết bị là generic, thay bằng datasheet thật.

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
