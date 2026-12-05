# Project Roadmap & Implementation Plan (`PLAN.md`)

Kế hoạch triển khai từng bước bám sát các mốc thời gian của **2027 IEEE AP-S Student Design Contest**.

---

## Mốc thời gian cuộc thi (Key Deadlines)
* **31/12/2026:** Hạn nộp Preliminary Proposal (PDF tối đa 4 trang, Times New Roman 12pt, gồm System Description, Demo Setup, BOM $\le \$1,500$, Mentor Letter).
* **22/01/2027:** Công bố danh sách các đội vào Bán kết (nhận tài trợ tối đa **US \$1,500** để chế tạo và đo kiểm).
* **24/05/2027:** Hạn nộp tài liệu vòng Chung kết (Báo cáo kỹ thuật, Video demo, Hướng dẫn).
* **20–25/06/2027:** Trình diễn trực tiếp (*On-site Demonstration*) tại Hội nghị **IEEE AP-S Symposium 2027 – Kyoto, Japan**.

---

## Giai đoạn 1: Khởi tạo & Mô phỏng cho Proposal (Từ nay đến 31/12/2026)
- [ ] **Bước 1.1 – Chốt bài toán ăng-ten (2.4 GHz):**
  - Thiết kế mảng 3 phần tử bố trí theo **mặt phẳng ngang** (tránh xếp dọc) hỗ trợ lái búp sóng phương ngang + chuyển đổi phân cực (H/V hoặc $\pm 45^\circ$).
  - Mô phỏng trên **Ansys HFSS / CST** (`hardware/antenna_sim/`): chứng minh $S_{11} < -10\text{ dB}$, góc lái **Main Beam**, độ sâu **Pattern Null ($\ge 15\text{ dB}$)** và phân cực chéo khi dùng mô hình RLC thực tế của RF switch / PIN diode.
- [ ] **Bước 1.2 – Thử nghiệm nhanh CSI trên 1 bộ ESP32-S3 + Router COTS:**
  - Cài **VS Code + ESP-IDF Extension**, clone `espressif/esp-csi` vào `firmware/components/`.
  - Nạp ví dụ thu CSI thụ động (`esp_wifi_set_promiscuous` + `esp_wifi_set_csi`) trên 1 mạch ESP32-S3 với Tx1 để kiểm chứng tốc độ gói tin và độ ổn định biên độ/pha.
- [ ] **Bước 1.3 – Hoàn thiện Proposal (4 trang) & Xin thư Mentor:**
  - Viết Proposal trong `docs/proposal/` gồm: kiến trúc Receive-Only 2 Tx + 3 Rx, kết quả mô phỏng ăng-ten, kịch bản Smart Room, bảng [`BOM.md`](BOM.md) ($\le \$1,500$) và chữ ký Mentor (thành viên IEEE AP-S).

## Giai đoạn 2: Gia công phần cứng & Đo kiểm RF (Tháng 01 – 03/2027)
- [ ] **Bước 2.1 – Mua linh kiện theo `BOM.md`:** Đặt ESP32-S3 (bản hỗ trợ đầu nối RF ngoài U.FL/SMA), RF Switch (`PE42440` / `SKY13414-485LF`), PIN diode (`BAR64-02V` / `SMP1345-079LF`), tụ/cuộn cảm bias-tee và 2 router Wi-Fi COTS.
- [ ] **Bước 2.2 – Thiết kế PCB & Gia công đợt 1 (FR4 Prototype):**
  - Vẽ schematic và layout trên **KiCad** (`hardware/pcb_kicad/`), tích hợp mạch DC bias-tee tách RF/DC.
  - Hàn thử 1 bộ, đo $S_{11}$ trên **VNA** (`hardware/measurements/`) để hiệu chỉnh kích thước mạch trước khi đặt bản **Rogers RO4003C** (nếu cần giảm suy hao).
- [ ] **Bước 2.3 – Đo đồ thị bức xạ (Anechoic Chamber):**
  - Đo và lưu đồ thị Gain, góc lái Main Beam và góc Pattern Null ở các trạng thái GPIO khác nhau để làm bảng tra thực tế cho firmware.

## Giai đoạn 3: Lập trình Firmware ESP32-S3 & Gateway Backend (Tháng 03 – 04/2027)
- [ ] **Bước 3.1 – Hoàn thiện Firmware `firmware/esp32s3_rx/`:**
  - Lập trình module `antenna_ctrl` (quét các trạng thái búp sóng/phân cực theo chu kỳ trong Sensing Mode; khóa búp chính & null trong Communication Mode).
  - Tích hợp `esp-dsp` tính biên độ CSI, lọc thông dải 0.2–5 Hz và tính `motion_score` ngay trên MCU.
  - Đảm bảo kiểm tra kỹ bằng máy phân tích phổ/log Wi-Fi rằng **ăng-ten tái cấu hình hoàn toàn không phát xạ (100% Receive-Only)**.
- [ ] **Bước 3.2 – Hoàn thiện Gateway Python & Thuật toán Fusion (`software/`):**
  - Kết nối đồng thời `Rx1, Rx2, Rx3` qua UART/USB (`software/gateway/rx_reader.py`).
  - Hiệu chuẩn mức nền phòng trống (`data/baseline/`) và tinh chỉnh ngưỡng `motion_threshold`, `persistence_seconds` trong `software/config/system_config.yaml` cho `MultiRxFusionEngine` (`OR + Temporal Persistence`).
- [ ] **Bước 3.3 – Tích hợp Cloud & Smart Room Demo:**
  - Kết nối Gateway với **Modem 2 (Tx2)** đẩy trạng thái JSON gọn lên MQTT/Cloud (`software/cloud/cloud_client.py`) để điều khiển bật/tắt đèn thông minh.
  - Xây dựng giao diện trực quan trên **Streamlit** (`software/dashboard/app.py`).

## Giai đoạn 4: Kiểm thử toàn phòng & Đóng gói đi thi (Tháng 04 – 06/2027)
- [ ] **Bước 4.1 – Thử nghiệm thực tế trong căn phòng mẫu (3 Rx + 2 Tx):**
  - Đo độ chính xác phát hiện người (Accuracy, False Positive Rate) tại 3 vùng: bàn họp nhỏ + cửa phòng kín (Rx1), bàn họp lớn 10 ghế + bàn dưới (Rx2), khu sofa + quầy cong (Rx3), ở cả trạng thái **đi lại** và **ngồi yên**.
  - Đo hiệu năng *Communication Mode*: so sánh **SNR / PRR** từ Tx2 khi Tx1 (nhiễu) bật, trước và sau khi kích hoạt *Beam Steering + Pattern Null*.
- [ ] **Bước 4.2 – Quay Video Demo & Nộp báo cáo Chung kết (trước 24/05/2027).**
- [ ] **Bước 4.3 – Đóng gói vali demo mang sang Kyoto (20–25/06/2027):** Kiểm tra tính gọn nhẹ, nguồn cấp an toàn, kịch bản dựng nhanh trong 10–15 phút tại bàn triển lãm hội nghị.
