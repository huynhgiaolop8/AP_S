# 2027 IEEE AP-S Student Design Contest — ISAC Reconfigurable Receiving Antenna System

Dự án xây dựng hệ thống **ăng-ten thu tái cấu hình băng 2.4 GHz tích hợp Cảm biến và Truyền thông (ISAC)** sử dụng **1 Router Wi-Fi COTS (Tx)** và **3 Node thu ESP32 (Rx)** nối qua **Bus RS485 trên cáp mạng Cat6** phục vụ cuộc thi **18th IEEE AP-S Student Design Contest (2027)**.

---

## Tài liệu cốt lõi của Dự án
* [**ARCHITECTURE.md**](ARCHITECTURE.md): Kiến trúc **1 COTS Tx + 3 Rx**, cơ chế luân phiên cực nhanh (*Fast Time-Multiplexing*), nguyên lý *Strictly Receive-Only*, giao thức RS485 Master-Slave Polling trên cáp Cat6 và thuật toán hợp nhất dữ liệu.
* [**PLAN.md**](PLAN.md): Lộ trình triển khai từng bước bám sát các mốc thời gian của cuộc thi (31/12/2026 $\rightarrow$ 06/2027 tại Kyoto).
* [**BOM.md**](BOM.md): Bảng dự toán vật tư linh kiện ước tính trong hạn mức \$1,500 của ban tổ chức.

---

## Cấu trúc Thư mục

```text
AP_S/
├── ARCHITECTURE.md                 # Kiến trúc 1 Tx + 3 Rx + RS485 Cat6
├── PLAN.md                         # Kế hoạch thực hiện từng giai đoạn
├── BOM.md                          # Dự toán vật tư & linh kiện RF
├── pyproject.toml                  # Cấu hình pytest (pythonpath = ["."])
├── firmware/
│   ├── components/                 # Nơi clone espressif/esp-csi
│   └── esp32s3_rx/                 # Project ESP-IDF cho 3 node ESP32 (S3 hoặc WROOM-32U)
│       ├── idf_component.yml       # Khai báo phụ thuộc espressif/esp-dsp
│       ├── sdkconfig.defaults      # Bật sẵn Wi-Fi CSI
│       └── main/
│           ├── app_config.h        # [TINH CHỈNH] RX_NODE_ID, GPIO ăng-ten, UART2 RS485, ngưỡng
│           ├── csi_dsp.c / .h      # Edge DSP: tính biên độ CSI, lọc thích nghi, đo SNR/PRR
│           ├── rs485_bus.c / .h    # RS485 Half-Duplex Slave + XOR Checksum
│           └── main.c              # Thu CSI thụ động & vòng lặp Luân phiên cực nhanh
├── software/
│   ├── requirements.txt            # Thư viện xử lý dữ liệu (numpy, scipy, pyserial, paho-mqtt...)
│   ├── config/
│   │   └── system_config.yaml      # [TINH CHỈNH] Cổng COM RS485, ngưỡng vùng, persistence, Cloud
│   ├── main_pipeline.py            # Trình chạy xử lý dữ liệu trung tâm (Headless CLI)
│   ├── gateway/
│   │   ├── rs485_protocol.py       # Đóng gói lệnh @POLL & kiểm tra checksum $DATA
│   │   ├── rx_reader.py            # RS485MasterPoller (hỏi lần lượt Rx1..Rx3) + SimulatedRxPoller
│   │   └── fusion_engine.py        # Hợp nhất OR + Temporal Persistence + Hysteresis + SNR/PRR
│   ├── sensing/
│   │   └── csi_processor.py        # Parse IQ ESP32, Hampel, Bandpass 0.2-5 Hz & BaselineCalibrator
│   └── cloud/
│       └── cloud_client.py         # Đẩy trạng thái gọn lên Cloud qua kết nối riêng của Laptop
└── tests/                          # Unit tests cho RS485 protocol, CSI DSP & Fusion
```

---

## Chạy thử nghiệm nhanh (Không cần phần cứng & Không giao diện đồ họa)

```powershell
cd E:\AP_S
pip install -r software\requirements.txt
pytest
python -m software.main_pipeline --simulate --cycles 20
```

Khi kết nối thật 3 Rx qua cáp Cat6 vào đầu chuyển **USB-to-RS485**, sửa đúng cổng `serial_port` (ví dụ `COM3`) trong [`software/config/system_config.yaml`](software/config/system_config.yaml) rồi chạy:

```powershell
python -m software.main_pipeline
```
