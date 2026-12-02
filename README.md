# SolarDesign

Phần mềm thiết kế hệ thống điện mặt trời **hoà lưới (on-grid)** và **xuất BOM** (XLSX / CSV / JSON / Markdown).
Không phụ thuộc thư viện ngoài (chỉ cần `openpyxl` nếu xuất XLSX).

## Dùng nhanh

```bash
pip install -e ".[dev]"
solardesign init > myproject.json         # file project mẫu
solardesign catalog                       # xem pin/inverter trong catalog
solardesign design examples/house_10kwp.json -o out -f xlsx csv md json
pytest
```

## Phần mềm tính gì?

1. **String sizing**: Voc lạnh (Tmin) ≤ Vdc max; Vmp nóng (Tmax + 30°C) ≥ MPPT min; Vmp lạnh ≤ MPPT max.
2. **Số inverter & phân bổ string/MPPT**: kiểm tra số string/MPPT, Isc/MPPT, DC/AC ratio. Tự chọn inverter nếu bạn không chỉ định.
3. **Cáp DC/AC**: chọn tiết diện theo dòng (1.25×) và sụt áp.
4. **Bảo vệ**: SPD DC/AC, cầu chì string (khi ≥3 string song song), MCB/MCCB, RCD, cách ly DC.
5. **Giá đỡ**: ray, nối ray, móc/chân L/khung tam giác, kẹp giữa/biên theo bố trí hàng.
6. **BOM** theo nhóm hạng mục + sản lượng ước tính (kWp × PSH × 365 × PR).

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
