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

Để quan sát CSI trực tiếp bằng Tkinter với một hoặc nhiều bo ESP32-S3 qua USB, xem mục [Đo CSI qua USB-UART](#đo-csi-qua-usb-uart).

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

## Đo CSI qua USB-UART

Kết nối mỗi **ESP32-S3 N16R8** qua một cổng **USB-to-UART (UART0, 115200 baud)**. Dùng cùng firmware đo cho từng bo. Nạp firmware này sẽ thay ứng dụng trên bo được chọn. Từ ESP-IDF PowerShell (đã kiểm tra với 6.1.1), thay `COM18` bằng cổng thực tế rồi chạy

```powershell
cd E:\AP_S\firmware\esp32s3_csi_monitor
idf.py -p COM18 build flash
```

Đóng chương trình đang giữ cổng COM, kể cả `idf.py monitor`. Trong PowerShell ở thư mục dự án, dùng Python 3.10+ có Tkinter để mở GUI

```powershell
cd E:\AP_S
python -m pip install -r software\requirements.txt
python -m software.dashboard.csi_monitor
```

1. Cắm một bo, GUI tự hiện một thẻ **Rx · COM** sau khi nhận diện firmware. Khi có bốn bo nối USB, cả bốn thẻ cùng hoạt động. Mỗi thẻ có bộ lọc, đồ thị và thống kê riêng. Rút bo sẽ đóng thẻ tương ứng. Số Rx là nhãn hiển thị trong phiên. Dùng **Chọn cổng…** để thử lại hoặc chọn bộ chuyển USB-UART khác.
2. Mở thẻ của bo rồi nhấn **Quét router thụ động**. ESP32 nghe beacon và trả về tối đa 32 router kèm BSSID, kênh và RSSI lúc quét.
3. Chọn một dòng hoặc nhập BSSID của radio **2,4 GHz** và kênh chính của nó. Nhấn **Bắt đầu thu**. ESP32 và máy tính có thể đo qua USB mà không cần kết nối vào Wi-Fi đang đo.
4. Đồ thị **RSSI (dBm)** hiển thị tín hiệu của các khung router phát trong 30 giây gần nhất. GUI hỏi ESP32 khoảng 6 lần mỗi giây và ghi RSSI khi có khung mới. Số khung quản lý và dữ liệu cho biết bo vẫn đang nghe thấy router ngay cả khi CSI chưa có mẫu.
5. Đồ thị **Biên độ CSI** cập nhật khi ESP32 nhận được mẫu I/Q hợp lệ. Khi CSI đến thưa, GUI giữ mẫu cuối và ghi số giây kể từ mẫu đó. Đổi BSSID hoặc quét lại sẽ bắt đầu phiên mới.


Nếu bo vẫn chạy firmware ISAC_RX của dự án và đang in log theo chu kỳ, thẻ Rx có thể hiển thị RSSI tổng hợp. Chọn router và vẽ CSI từng sóng mang cần firmware đo USB. Với mô-đun ESP32-S3-WROOM-1, dùng anten PCB tích hợp. Biến thể WROOM-1U dùng anten ngoài qua đầu nối. [Bảng thông số anten của Espressif](https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf#page=2)

ESP32 dùng quét thụ động và lọc MAC nguồn, kênh ngay trong callback CSI. USB chỉ chuyển số đo và lệnh điều khiển. Cách diễn giải byte I/Q và cờ `first_word_invalid` theo [tài liệu CSI của Espressif](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/wifi-driver/wifi-vendor-features.html#wi-fi-channel-state-information).
