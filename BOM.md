# Bill of Materials (`BOM.md`) — Dự toán Hệ thống ISAC (3 Rx + 2 Tx)

> **Lưu ý về ngân sách cuộc thi:** Đội lọt vào vòng Bán kết **2027 IEEE AP-S Student Design Contest** được hỗ trợ tối đa **US \$1,500**.
> **Lưu ý về đơn giá:** Các mức giá dưới đây là **ước tính tham khảo (Estimated USD)** phục vụ lập dự toán BOM sơ bộ cho Proposal; cần cập nhật theo báo giá thực tế từ nhà cung cấp (Mouser, DigiKey, LCSC, nhà xưởng PCB) trước khi đặt hàng.

---

## 1. Khối Thu & Điều khiển tại Biên (3 Rx + 1 Dự phòng = 4 bộ)

| STT | Hạng mục & Linh kiện gợi ý | Quy cách kỹ thuật chính | SL | Đơn giá ước tính (USD) | Thành tiền (USD) | Ghi chú |
| :-: | :--- | :--- | :-: | :-: | :-: | :--- |
| 1 | **Vi điều khiển ESP32-S3** (VD: `ESP32-S3-DevKitC-1` bản `WROOM-1U` có đầu nối ăng-ten ngoài U.FL) | Dual-core 240 MHz, hỗ trợ `esp-csi`, `esp-dsp`, có cổng U.FL nối ăng-ten rời | 4 | \$12.00 | \$48.00 | 3 nút chính + 1 dự phòng |
| 2 | **IC Chuyển mạch RF (RF Switch SP4T)** (VD: `PE42440` hoặc `SKY13414-485LF`) | 0.1–3.0/3.8 GHz, suy hao chèn ~0.5 dB @ 2.4 GHz, điều khiển CMOS tiêu thụ dòng thấp | 12 | \$3.50 | \$42.00 | Chuyển chọn phần tử/góc búp |
| 3 | **PIN Diode RF** (VD: `BAR64-02V` hoặc `SMP1345-079LF`) | Điện trở thuận thấp (~1.5–2.1 $\Omega$), điện dung tắt thấp (~0.15 pF) ở 2.4 GHz | 40 | \$0.80 | \$32.00 | Tái cấu hình phân cực / phần tử ký sinh |
| 4 | **Linh kiện thụ động Bias-Tee & Nguồn** | Cuộn cảm chặn RF (22–47 nH), tụ chặn DC (10–100 pF), điện trở 0402/0603 | 1 lot | \$35.00 | \$35.00 | Tách đường DC điều khiển và RF |
| 5 | **Đầu nối SMA Female & Cáp U.FL–SMA** | Trở kháng $50\,\Omega$, cáp đồng trục suy hao thấp | 12 | \$4.50 | \$54.00 | Nối PCB ăng-ten với ESP32-S3 & VNA |
| 6 | **Nguồn cấp cho các Rx** | Pin Li-ion 18650 + mạch sạc USB-C hoặc Adapter 5V/cáp USB-C | 4 | \$12.00 | \$48.00 | Cấp nguồn độc lập cho từng góc phòng |
| | **Tổng Khối Rx & Điều khiển RF** | | | | **\$259.00** | |

---

## 2. Khối Ăng-ten Tái Cấu Hình (Mảng ngang 3 phần tử @ 2.4 GHz)

| STT | Hạng mục | Quy cách kỹ thuật chính | SL | Đơn giá ước tính (USD) | Thành tiền (USD) | Ghi chú |
| :-: | :--- | :--- | :-: | :-: | :-: | :--- |
| 7 | **Gia công PCB thử nghiệm Đợt 1 (FR4)** | PCB 2 lớp, hoàn thiện ENIG, test matching và mạch bias trước | 1 lot | \$60.00 | \$60.00 | Thử nghiệm & hiệu chỉnh với VNA |
| 8 | **Gia công PCB chính Đợt 2 (Rogers RO4003C)** | Vật liệu cao tần tổn hao thấp ($\tan\delta \approx 0.0027$), gia công 4–6 bo mảng 3 phần tử | 1 lot | \$280.00 | \$280.00 | 3 bo lắp chính thức + bo dự phòng/đo |
| 9 | **Khung gá cơ khí phi kim loại** | Mica / In 3D PLA, ốc vít Nylon M3 (tránh nhiễu bức xạ ăng-ten) | 1 lot | \$45.00 | \$45.00 | Cố định góc hướng ăng-ten tại 3 góc |
| | **Tổng Khối Ăng-ten** | | | | **\$385.00** | |

---

## 3. Khối Bộ phát COTS (Tx1, Tx2) & Hạ tầng Gateway

| STT | Hạng mục | Quy cách kỹ thuật chính | SL | Đơn giá ước tính (USD) | Thành tiền (USD) | Ghi chú |
| :-: | :--- | :--- | :-: | :-: | :-: | :--- |
| 10 | **Modem Wi-Fi COTS #1 (`Tx1` – Sensing)** | Router Wi-Fi thương mại 2.4 GHz **nguyên bản**, ăng-ten ngoài xoay được | 1 | \$45.00 | \$45.00 | Đặt vùng trung tâm (Kênh 1) |
| 11 | **Modem Wi-Fi COTS #2 (`Tx2` – Communication)** | Router Wi-Fi thương mại 2.4 GHz **nguyên bản**, ăng-ten ngoài xoay được | 1 | \$45.00 | \$45.00 | Link dữ liệu & Gateway Cloud (Kênh 11) |
| 12 | **USB Hub cấp nguồn & Cáp LAN Cat6** | USB Hub chia cổng đọc 3 ESP32-S3 vào Laptop/Gateway + cáp LAN | 1 lot | \$40.00 | \$40.00 | Dùng khi chạy Demo trực tiếp |
| | **Tổng Khối Tx & Mạng** | | | | **\$130.00** | |

---

## 4. Khối Demo Smart Room, Đo kiểm RF & Dự phòng

| STT | Hạng mục | Quy cách kỹ thuật chính | SL | Đơn giá ước tính (USD) | Thành tiền (USD) | Ghi chú |
| :-: | :--- | :--- | :-: | :-: | :-: | :--- |
| 13 | **Thiết bị Demo Phòng thông minh** | Bóng đèn thông minh Wi-Fi / Ổ cắm Smart Plug điều khiển qua Cloud | 2 | \$15.00 | \$30.00 | Minh họa bật/tắt đèn khi có người |
| 14 | **Phụ kiện đo kiểm RF** | Tải chuẩn $50\,\Omega$ SMA, bộ suy hao cố định SMA (10 dB / 20 dB) | 1 lot | \$80.00 | \$80.00 | Phục vụ đo VNA và test ngưỡng nhiễu |
| 15 | **Phí vận chuyển quốc tế & Dự phòng** | Ship linh kiện RF (Mouser/DigiKey/PCB) & linh kiện thay thế | 1 lot | \$150.00 | \$150.00 | Tránh đội giá khi đặt mạch Rogers |
| | **Tổng Khối Demo, Đo kiểm & Dự phòng** | | | | **\$260.00** | |

---

## Tổng kết Ngân sách Dự toán

| Nhóm hạng mục | Tổng ước tính (USD) |
| :--- | :---: |
| 1. Khối Rx & Điều khiển RF | \$259.00 |
| 2. Khối Ăng-ten Tái Cấu Hình (FR4 + Rogers RO4003C) | \$385.00 |
| 3. Khối Bộ phát COTS (Tx1, Tx2) & Hạ tầng | \$130.00 |
| 4. Khối Demo Smart Room, Đo kiểm & Dự phòng | \$260.00 |
| **TỔNG CỘNG DỰ TOÁN** | **\$1,034.00** |
| **Hạn mức tối đa của Cuộc thi (2027 IEEE AP-S)** | **\$1,500.00** |
| *Quỹ dự phòng còn lại (có thể nâng cấp Gateway Raspberry Pi nếu cần)* | *\$466.00* |
