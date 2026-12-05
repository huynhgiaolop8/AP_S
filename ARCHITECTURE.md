# System Architecture — 2027 IEEE AP-S ISAC Wi-Fi System

> **Chủ đề cuộc thi:** *Reconfigurable Receiving Antennas for Integrated Sensing and Communications (ISAC)*
> **Nguyên tắc bắt buộc:** Toàn bộ phần cứng ăng-ten tái cấu hình và khối thu RF tự thiết kế hoạt động **thuần túy ở chế độ thu (*Strictly Receive-Only*)**.

---

## 1. Tổng quan thiết bị & Bố trí trong phòng thử nghiệm

Hệ thống gồm **2 Modem Wi-Fi COTS (Tx)** và **3 Node thu (Rx)** bố trí cho khu vực phòng chính (loại trừ phòng nhỏ tuyệt mật ở góc trên trái không đặt thiết bị bên trong):

| Thành phần | Vị trí trong phòng | Vai trò & Cấu hình |
| :--- | :--- | :--- |
| **Tx1 (Modem Sensing)** | Vùng trung tâm phòng (hoặc đầu trái bàn họp dài), cao ~1.5–2 m | Router Wi-Fi COTS **không chỉnh sửa phần cứng**, phát liên tục trên **Kênh 1** (2.4 GHz) làm nguồn chiếu xạ môi trường (*ambient illuminator*) cho Sensing Mode. |
| **Tx2 (Modem Communication)** | Tách góc/khoảng cách với Tx1 (đầu phải bàn họp hoặc tường phải, lệch góc $\ge 30^\circ\text{--}45^\circ$ nhìn từ Rx) | Router Wi-Fi COTS đóng vai trò *"specified COTS TX"* trên **Kênh 11** (hoặc kiểm thử cùng kênh khi bật chế độ triệt nhiễu), phục vụ đường truyền dữ liệu Communication Mode và đẩy dữ liệu Gateway ra Cloud. |
| **Rx1** | Góc trên phải | **ESP32-S3 + Mảng 3 ăng-ten ngang tái cấu hình phân cực/búp sóng**. Phủ bàn họp nhỏ 4 ghế, nửa trên bàn họp dài và vùng trước cửa phòng nhỏ tuyệt mật. |
| **Rx2** | Góc dưới phải | **ESP32-S3 + Mảng 3 ăng-ten ngang**. Phủ bàn họp lớn 10 ghế, nửa phải phòng và bàn làm việc phía dưới. |
| **Rx3** | Góc dưới trái (khu quầy cong) | **ESP32-S3 + Mảng 3 ăng-ten ngang**. Phủ khu sofa, bảng trắng, quầy cong và nửa trái phòng chính. |
| **Gateway / PC Cục bộ** | Bàn điều khiển / Demo | Nhận bản tin trạng thái nhẹ từ 3 Rx qua USB/UART (hoặc đường telemetry tách biệt RF), chạy hợp nhất đa nút, hiển thị Dashboard và kết nối Tx2 để đẩy trạng thái lên Cloud / bật tắt đèn. |

*(Ghi chú: Không cần kéo dây nối giữa 3 Rx với nhau. Nếu muốn thử nghiệm kịch bản triệt nhiễu bằng phân cực khi 2 Tx đặt gần nhau, có thể xoay ăng-ten ngoài có khớp xoay của router COTS Tx1 theo phương đứng và Tx2 theo phương ngang).*

---

## 2. Kiến trúc luồng tín hiệu & Hai chế độ ISAC

```mermaid
flowchart LR
    subgraph RF_Space["Môi trường vô tuyến 2.4 GHz (Strictly Receive-Only ở phía Rx)"]
        Tx1["Tx1: COTS Wi-Fi Modem 1\n(Sensing Illuminator)"]
        Tx2["Tx2: COTS Wi-Fi Modem 2\n(Communication Target / Interferer)"]
        Human["Người di chuyển / ngồi\n(Tán xạ đa tia & Fresnel)"]
        Tx1 --> Human
        Human --> Rx1
        Human --> Rx2
        Human --> Rx3
        Tx1 -.->|"Nhiễu đồng kênh khi test Null"| Rx1
        Tx2 -->|"Data Link"| Rx1
    end

    subgraph Rx_Node["Mỗi Node Rx (Rx1, Rx2, Rx3)"]
        Ant["Mảng 3 ăng-ten ngang\n(Steering + Polarization H/V)"]
        SW["RF Switch / PIN Diode\n(Điều khiển qua GPIO)"]
        ESP["ESP32-S3 (ESP-IDF + esp-csi)\nThu thụ động + Edge DSP (esp-dsp)"]
        Ant --> ESP
        ESP -->|"GPIO State"| SW
        SW --> Ant
    end

    subgraph Backend["Gateway / PC & Smart Room"]
        GW["Gateway / PC (Python)\nMulti-Rx Fusion (OR + Persistence)"]
        UI["Streamlit Dashboard\n(Demo IEEE AP-S)"]
        Cloud["Cloud MQTT / HTTP\n(Qua Modem Tx2)"]
        Light["Đèn thông minh / Cập nhật phòng"]
        ESP -->|"USB/UART (JSON gọn)"| GW
        GW --> UI
        GW -->|"Chiều đẩy dữ liệu tách biệt RF"| Cloud
        Cloud --> Light
    end
```

---

## 3. Cơ chế hoạt động của 2 Chế độ

### 3.1. Sensing Mode (Phát hiện người hiện diện & Định vùng)
1. **Thu thụ động (*Passive CSI Sniffing*):** ESP32-S3 bật chế độ *Promiscuous* (`esp_wifi_set_promiscuous(true)`) trên kênh của **Tx1**, lọc đúng địa chỉ MAC nguồn của Tx1 để trích xuất CSI (`esp_wifi_set_csi`) mà **không cần ghép nối (associate) hay phát ACK/Probe lên router**.
2. **Quét không gian bằng ăng-ten tái cấu hình:** GPIO trên ESP32-S3 lần lượt chuyển qua $N$ trạng thái búp sóng ngang và phân cực (ví dụ 3 góc phương vị $\times$ 2 phân cực H/V, mỗi trạng thái giữ ~50 ms).
3. **Xử lý Edge DSP trên ESP32-S3:**
   * Loại bỏ các sóng mang phụ nhiễu/cạnh băng.
   * Tính biên độ từ các cặp $(I, Q)$ và áp dụng lọc thông dải **0.2–5 Hz** (bắt chuyển động đi lại, cử động ngồi và nhịp thở; loại bỏ trôi DC).
   * So sánh độ lệch chuẩn/phương sai hiện tại với mức nền phòng trống (*Baseline*) để ra chỉ số `motion_score`.
   * Đóng gói kết quả gọn (~60 byte JSON) xuất ra Gateway, **không đẩy luồng CSI thô nặng nề lên Cloud** để tránh nghẽn mạng và tiết kiệm năng lượng.
4. **Hợp nhất 3 Rx trên Gateway (`software/gateway/fusion_engine.py`):**
   * Vì 3 Rx phụ trách 3 góc/vùng khác nhau của phòng chính, không dùng quy tắc bỏ phiếu `>= 2/3` (sẽ bỏ sót người ngồi yên tại một góc).
   * Dùng **Logic `OR` kết hợp Lọc bền vững theo thời gian (*Temporal Persistence*)**: chỉ cần $\ge 1$ Rx có `motion_score` vượt ngưỡng liên tục trong `persistence_seconds` (mặc định 2.5 s) $\rightarrow$ xác nhận **Phòng có người**; vùng nào có `motion_score` cao nhất là vùng đang có người hoạt động. Khi người đứng ở vùng giao trung tâm, nhiều Rx cùng ghi nhận giúp tăng độ chính xác khoanh vùng.

### 3.2. Communication Mode (Truyền thông ổn định & Triệt nhiễu)
1. **Thiết lập đường thu với Tx2:** ESP32-S3 thu luồng gói tin từ **Tx2 (specified COTS TX)** trong khi **Tx1** (hoặc nguồn nhiễu) phát đồng thời để kiểm tra khả năng chống nhiễu.
2. **Beam Steering + Pattern Nulling / Polarization Mismatch:**
   * Ăng-ten tái cấu hình chuyển sang trạng thái hướng **Main Beam** về phía **Tx2** để tối đa hóa công suất thu.
   * Đồng thời đặt **Pattern Null** (khe suy hao sâu $\ge 15\text{ dB}$ nhờ giao thoa triệt tiêu giữa 3 phần tử) hoặc **phân cực trực giao** hướng về **Tx1** để dập tắt nhiễu trực tiếp ngay tại tầng RF trước khi vào ESP32-S3.
3. **Đánh giá hiệu năng:** Đo sự cải thiện về **RSSI, SNR và Tỷ lệ nhận gói thành công (PRR)** khi bật chế độ tái cấu hình so với khi để mặc định.

---

## 4. Tách biệt các vị trí cấu hình để tinh chỉnh về sau

Để dễ hiệu chỉnh khi thử nghiệm thực tế tại phòng thí nghiệm và khi mang sang Kyoto thi đấu, toàn bộ tham số tinh chỉnh được tách riêng khỏi logic chính:
* **Firmware ESP32-S3:** Chỉnh toàn bộ chân GPIO, MAC của Tx1/Tx2, kênh Wi-Fi, ngưỡng `MOTION_SCORE_THRESHOLD` tại [`firmware/esp32s3_rx/main/app_config.h`](firmware/esp32s3_rx/main/app_config.h) và cấu hình build tại [`firmware/esp32s3_rx/sdkconfig.defaults`](firmware/esp32s3_rx/sdkconfig.defaults).
* **Gateway & Thuật toán hợp nhất:** Chỉnh cổng COM/Serial của 3 Rx, tên vùng, `persistence_seconds`, và thông số MQTT/Cloud tại [`software/config/system_config.yaml`](software/config/system_config.yaml).
