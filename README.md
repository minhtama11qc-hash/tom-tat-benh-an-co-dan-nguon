# A03 – Tóm tắt bệnh án khoa Nội có dẫn nguồn (demo)

Bản thử cho hackathon. **Chỉ dùng ca bệnh mô phỏng, không dùng để khám chữa bệnh và không nhập bệnh án thật.**

AI đọc 8 phiếu lúc tiếp nhận và rút thành một trang tóm tắt, bấm vào mỗi ý là thấy câu gốc.
Code (không phải AI) kiểm tra lại câu trích, con số, từ phủ định và báo chỗ các phiếu ghi lệch nhau.

Cài đặt (Windows, PowerShell, Python 3.13):

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy khoa_api.env.mau khoa_api.env
.venv\Scripts\python -m streamlit run app.py
```

Kiểm tra: `test_loi.py`, `test_app.py`, `test_app_khung.py`, `eval.py`, `benchmark.py`, chạy bằng `.venv\Scripts\python -X utf8 <tên tệp>`.

- `mau_phieu/`: 8 mẫu trống ban hành kèm **Thông tư 32/2023/TT-BYT** ngày 31/12/2023 của Bộ Y tế, cắt nguyên trang từ
  Phụ lục XXVIII (01/BV1 Bệnh án Nội khoa) và Phụ lục XXIX (39, 29, 40, 44, 16, 38, 36/BV2)
  - Nguồn tải (30/12/2026): bản PDF đăng ở https://benhvienbacha.vn (hai phụ lục). Chưa tìm được bản trên Công báo
  - Mã ghi theo danh mục đầu phụ lục; trên trang mẫu có chỗ in khác kiểu (vd `29/BV-02`, `39/BV1`)
  - Thông tư 25/2026/TT-BYT (sửa Thông tư 32) chỉ thay mẫu ở Phụ lục XXIV và bỏ Phụ lục XXVI, không đụng tới hai phụ lục trên
  - 8 mẫu do nhóm tự chọn, chưa phải danh sách chính thức của đề. Chỉ 01/BV1 là mẫu riêng của Nội khoa, còn lại dùng chung
  - Ca mẫu chỉ điền các ô cần cho demo, không đủ mọi ô của mẫu. Phần bệnh sử, tiền sử của 01/BV1 trùng với 29/BV2 nên không chép lại
- `ca/`: 10 ca bệnh mô phỏng (tên, địa chỉ, thân nhân đều bịa) kèm đáp án: 8 ca có lỗi cài sẵn, 2 ca (09, 10) không có lỗi. AI soạn, **chưa có người chuyên môn duyệt**;
  duyệt xong thì điền tên vào ô `duyet`
- `tao_ca.py`: dùng AI soạn thêm ca, code cài lỗi vào để biết chắc đáp án
- `loi.py`: trích dữ kiện, kiểm tra câu gốc, so khớp giữa các phiếu
- `app_khung.py`: web có menu bên trái. Theo ca: Tổng quan ca bệnh (tóm tắt, xem nguồn, chỗ cần chú ý), Nhìn nhanh (nhiều khung trên một màn hình), Biểu mẫu tiếp nhận, Phiếu nguồn. Cả khoa: Tổng quan khoa, Bệnh nhân, Thuốc, Báo cáo. Các con số do code tính từ phiếu mô phỏng, không gọi AI.
  Chạy: `.venv\Scripts\python -m streamlit run chay_web.py`
- `app.py`: giao diện một màn hình; phần kỹ thuật và chấm điểm nằm ở thanh bên
- `VIET_TAT.md`: nghĩa các chữ viết tắt, app đọc để hiện khi rê chuột
- `eval.py`: chấm bản tóm tắt so với đáp án và ngưỡng; `benchmark.py`: so AI với bản quy tắc (điểm, thời gian)

AI gọi qua API: dán khóa vào `khoa_api.env` (Gemini hoặc Groq, có cả hai thì dùng Gemini).
Chưa có khóa thì demo dùng bản quy tắc, không phải AI. Kết quả AI được lưu ở `ket_qua_ai/` để lúc
trình bày không cần gọi lại. Không gửi tên, địa chỉ, người thân; chỉ gửi các ô mô tả bệnh.
KHÔNG chia sẻ `khoa_api.env`. Bản miễn phí của Gemini có thể dùng nội dung gửi lên để cải thiện sản phẩm,
và điều khoản không cho dùng trong thực hành lâm sàng: chỉ dùng với ca mô phỏng.

Trước khi trình bày: nhờ người có chuyên môn duyệt 2 ca, nhóm thuốc `NHOM_THUOC` và các ngưỡng `KHOANG`.
