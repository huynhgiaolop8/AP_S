# Firmware Components (`firmware/components`)

Thư mục chứa các thư viện C/C++ dùng chung hoặc clone từ bên ngoài cho ESP-IDF:

- **`esp-csi`**: Clone repo chính chủ từ Espressif:
  ```bash
  git clone https://github.com/espressif/esp-csi.git
  ```
- **`antenna_ctrl/`** *(tạo sau)*: Driver đóng gói bảng tra trạng thái GPIO cho RF Switch / PIN diode (Sensing sweep states vs Communication nulling states).
- **`csi_dsp/`** *(tạo sau)*: Module trích xuất biên độ CSI, lọc thông dải 0.2–5 Hz bằng `esp-dsp` và tính `motion_score`.
