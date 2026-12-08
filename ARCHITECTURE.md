# System Architecture — 2027 IEEE AP-S ISAC Wi-Fi System (1 Tx + 3 Rx + RS485)

> **Chủ đề cuộc thi:** *Reconfigurable Receiving Antennas for Integrated Sensing and Communications (ISAC)*
> **Nguyên tắc bắt buộc:** Toàn bộ phần cứng ăng-ten tái cấu hình và khối thu RF tự thiết kế hoạt động **thuần túy ở chế độ thu (*Strictly Receive-Only*)**.

---

## 1. Kiến trúc phần cứng: 1 COTS Tx + 3 Rx + Bus RS485 qua cáp Cat6

Hệ thống sử dụng **1 Router Wi-Fi COTS duy nhất** đặt tại vùng trung tâm làm nguồn phát chung cho cả 2 chế độ theo cơ chế **luân phiên cực nhanh (*Fast Time-Multiplexing*)**, kết hợp **3 Node thu (Rx)** tại 3 góc phòng chính (loại trừ phòng nhỏ tuyệt mật ở góc trên trái).

| Thành phần | Vị trí & Kết nối | Vai trò trong hệ thống |
| :--- | :--- | :--- |
| **Tx (1 Router Wi-Fi COTS)** | Vùng trung tâm phòng, cao ~1.5–2 m | Router Wi-Fi thương mại **nguyên bản**, phát liên tục gói Beacon/UDP trên **Kênh 1 (2.4 GHz)** phục vụ đồng thời nguồn chiếu xạ Sensing và liên kết dữ liệu Communication. *(Có thể bật thêm hotspot/router phụ lệch góc khi test Pattern Null).* |
| **Rx1, Rx2, Rx3** | 3 góc phòng chính (Trên phải, Dưới phải, Dưới trái) | Mỗi Rx gồm **ESP32 (S3 hoặc WROOM-32U) + Mảng 3 ăng-ten ngang tái cấu hình phân cực/búp sóng**. Chạy ở chế độ thu thụ động (`Promiscuous + CSI`), không phát sóng RF. |
| **Bus RS485 qua cáp Cat6** | Nối chung 3 Rx về 1 cổng USB-to-RS485 trên Laptop | Dùng **1 cặp xoắn đôi (Xanh dương / Trắng-Xanh dương)** cho tín hiệu vi sai `A/B`, **cặp Nâu** cho `GND` (có thể tận dụng cặp Cam/Xanh lá cấp nguồn 5V). Chạy giao thức **Master-Slave Polling** chống xung đột đường truyền và dùng **checksum XOR** chống nhiễu dây dài. |
| **Laptop (Gateway & Backend)** | Bàn điều khiển / Demo | Đóng vai trò **RS485 Master** lần lượt hỏi dữ liệu từng Rx, chạy hợp nhất `OR + Temporal Persistence`, xuất log xử lý dữ liệu và đẩy trạng thái gọn lên Cloud qua card mạng riêng của Laptop. |

---

## 2. Cơ chế hoạt động "Luân phiên cực nhanh" (*Fast Time-Multiplexing*)

Vì mỗi ESP32 chỉ có 1 chuỗi thu RF (1T1R), mỗi Rx chia chu kỳ làm việc (mặc định **1000 ms**) thành 2 khe thời gian nối tiếp nhau liên tục:

```text
|<-------------- Chu kỳ 1000 ms (lặp liên tục) -------------->|
|========= Sensing Slot (800 ms) =========|== Comm Slot (200 ms) ==|
 Quét lần lượt 6 trạng thái ăng-ten        Khóa ăng-ten về hướng Tx
 (3 góc ngang x 2 phân cực H/V)            + đặt Null về hướng nhiễu
 -> Tính motion_score (CSI 0.2-5 Hz)       -> Đo RSSI, SNR, PRR
```

1. **Sensing Slot (800 ms):**
   * GPIO trên ESP32 chuyển mạch lần lượt qua các trạng thái búp sóng/phân cực (`ANT_SWEEP_DWELL_MS`).
   * Mỗi gói tin thu được từ `Tx` qua `esp_wifi_set_csi()` được trích xuất biên độ sóng mang con, lọc thông dải **0.2–5 Hz** và so sánh với nền tĩnh (*Baseline*) để tính `motion_score` và xác định `best_state`.
2. **Communication Slot (200 ms):**
   * Ăng-ten khóa về cấu hình tối ưu cho truyền thông (`COMM_LOCK_STATE` hoặc trạng thái có SNR cao nhất hướng về `Tx`, kết hợp đặt *Pattern Null* nếu có nguồn nhiễu).
   * ESP32 đo **RSSI**, **SNR (`rssi - noise_floor`)** và **Tỷ lệ nhận gói (`PRR`)** từ `Tx`.

---

## 3. Giao thức Bus RS485 trên cáp Cat6 (Chống xung đột & Chống nhiễu)

Vì cả 3 Rx dùng chung 1 cặp dây `A/B` bán song công (*Half-Duplex*), Laptop đóng vai trò **Master** hỏi lần lượt (*Round-Robin Polling*):
1. **Laptop gửi lệnh hỏi:** `@POLL,<rx_id>*<XOR_HEX>\n` (ví dụ `@POLL,1*3A\n`).
2. **Đúng Rx có ID tương ứng trả lời:**
   `$DATA,{"rx_id":1,"occupied":1,"motion_score":0.482,"best_state":2,"comm_state":0,"rssi":-54,"snr_db":24.5,"prr":0.95}*<XOR_HEX>\n`
3. **Kiểm tra toàn vẹn:** Phía nhận kiểm tra mã checksum XOR 8-bit (`*HH`). Mọi gói bị lỗi bit do nhiễu điện từ trên cáp Cat6 dài đều bị loại bỏ tự động mà không làm sai lệch trạng thái phòng.

---

## 4. Vị trí các file tinh chỉnh tham số

* **Firmware ESP32:** [`firmware/esp32s3_rx/main/app_config.h`](firmware/esp32s3_rx/main/app_config.h) (ID node, MAC của Tx, kênh Wi-Fi, chân GPIO ăng-ten, chân UART2 RS485, thời lượng 2 slot, ngưỡng `MOTION_SCORE_THRESHOLD`).
* **Python Gateway & DSP:** [`software/config/system_config.yaml`](software/config/system_config.yaml) (cổng COM của USB-to-RS485, baudrate `115200`, ngưỡng từng vùng, `persistence_seconds`, `empty_hold_seconds`, thông số Cloud).
