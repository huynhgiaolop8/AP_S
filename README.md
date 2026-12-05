# 2027 IEEE AP-S Student Design Contest — ISAC Reconfigurable Receiving Antenna System

Dự án xây dựng hệ thống **ăng-ten thu tái cấu hình băng 2.4 GHz tích hợp Cảm biến và Truyền thông (ISAC)** sử dụng sóng Wi-Fi thương mại (**COTS**) trên nền tảng **ESP32-S3** phục vụ cuộc thi **18th IEEE AP-S Student Design Contest (2027)**.

---

## Tài liệu cốt lõi của Dự án
* [**ARCHITECTURE.md**](ARCHITECTURE.md): Kiến trúc hệ thống (2 COTS Wi-Fi Modems + 3 Rx Nodes ESP32-S3), nguyên lý *Strictly Receive-Only*, cơ chế *Sensing* / *Pattern Nulling* và xử lý tín hiệu 2 tầng.
* [**PLAN.md**](PLAN.md): Lộ trình triển khai từng bước bám sát các mốc thời gian của cuộc thi (31/12/2026 $\rightarrow$ 06/2027 tại Kyoto).
* [**BOM.md**](BOM.md): Bảng dự toán vật tư linh kiện ước tính trong hạn mức \$1,500 của ban tổ chức.

---

## Cấu trúc Thư mục (Phân tách phần cứng, firmware, backend & tinh chỉnh)

```text
AP_S/
├── ARCHITECTURE.md                 # Kiến trúc tổng thể & luồng xử lý
├── PLAN.md                         # Kế hoạch thực hiện từng giai đoạn
├── BOM.md                          # Dự toán vật tư & linh kiện RF
├── .gitignore
├── docs/
│   └── proposal/                   # Bản thảo PDF 4 trang nộp vòng sơ khảo (31/12/2026)
├── hardware/
│   ├── antenna_sim/                # File mô phỏng HFSS / CST mảng 3 phần tử 2.4 GHz
│   ├── pcb_kicad/                  # Schematic & Layout KiCad (ăng-ten + bias-tee)
│   └── measurements/               # Kết quả đo VNA (S11) & Anechoic Chamber
├── firmware/
│   ├── components/                 # Nơi clone espressif/esp-csi & driver dùng chung
│   └── esp32s3_rx/                 # Project ESP-IDF cho 3 node ESP32-S3
│       ├── CMakeLists.txt
│       ├── idf_component.yml       # Khai báo phụ thuộc espressif/esp-dsp
│       ├── sdkconfig.defaults      # Bật CSI mặc định cho target esp32s3
│       └── main/
│           ├── app_config.h        # [TINH CHỈNH] Chân GPIO, MAC Tx1/Tx2, kênh, ngưỡng
│           └── main.c              # Skeleton thu CSI thụ động + điều khiển ăng-ten
├── software/
│   ├── requirements.txt            # Thư viện Python (numpy, scipy, streamlit, paho-mqtt...)
│   ├── config/
│   │   └── system_config.yaml      # [TINH CHỈNH] Cổng COM 3 Rx, vùng, persistence, Cloud
│   ├── gateway/                    # Đọc Serial 3 Rx & Hợp nhất (OR + Persistence)
│   ├── sensing/                    # Tiền xử lý CSI & hiệu chuẩn nền
│   ├── cloud/                      # Đẩy trạng thái gọn lên Cloud & điều khiển đèn
│   └── dashboard/                  # Giao diện trực quan Streamlit cho Demo
├── data/
│   ├── baseline/                   # Dữ liệu mẫu phòng trống
│   └── experiments/                # Dữ liệu đo kiểm thực nghiệm
└── tests/                          # Unit tests cho thuật toán hợp nhất & parser
```

---

## Cài đặt môi trường phát triển nhanh

### 1. Firmware (VS Code + Espressif ESP-IDF Extension)
1. Cài **VS Code** và Extension **ESP-IDF** (khuyên dùng v5.1 trở lên).
2. Clone thư viện CSI chính chủ của Espressif vào `firmware/components/`:
   ```powershell
   cd E:\AP_S\firmware\components
   git clone https://github.com/espressif/esp-csi.git
   ```
3. Mở thư mục `E:\AP_S\firmware\esp32s3_rx` bằng VS Code, chọn target `esp32s3`, chỉnh tham số tại `main/app_config.h` rồi build & flash.

### 2. Software Gateway & Dashboard (Python)
```powershell
cd E:\AP_S
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r software\requirements.txt
pytest
```

### 3. Khởi tạo Git (Nếu chưa khởi tạo repo tại `E:\AP_S`)
```powershell
cd E:\AP_S
git init
git add .
git commit -m "Initialize 2027 IEEE AP-S ISAC project structure"
```
