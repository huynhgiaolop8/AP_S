# Antenna Simulation (`hardware/antenna_sim`)

Lưu file mô phỏng điện từ (**Ansys HFSS** `.aedt` hoặc **CST Studio Suite** `.cst`) cho mảng 3 phần tử ăng-ten tái cấu hình băng 2.4 GHz (lái búp sóng phương ngang + đổi phân cực + tạo Pattern Null).

## Mục tiêu thông số cần xuất cho Proposal & Final Report
- Hệ số phản xạ $S_{11} < -10\text{ dB}$ trên dải 2.40–2.48 GHz ở mọi trạng thái chuyển mạch.
- Đồ thị bức xạ 2D (Azimuth plane) & 3D thể hiện rõ góc lái **Main Beam** và độ sâu **Pattern Null** ($\ge 15\text{ dB}$).
- Tỷ số phân cực chéo (XPD) hoặc độ cách ly giữa các trạng thái phân cực (H/V hoặc LHCP/RHCP).
- Mô hình linh kiện thực tế (RLC tương đương của PIN diode `BAR64-02V`/`SMP1345-079LF` hoặc RF Switch `PE42440`/`SKY13414-485LF`).
