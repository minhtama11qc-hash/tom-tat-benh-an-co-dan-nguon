"""Bấm thử giao diện từ đầu đến lúc tải được, cho cả hai ca."""
import os
from pathlib import Path

from streamlit.testing.v1 import AppTest

import loi

loi.TEP_KHOA = Path("khong-co-tep-nay")  # luôn thử bản quy tắc, không gọi mạng
for _, bien, _, _ in loi.NHA_CUNG_CAP:
    os.environ.pop(bien, None)


def nut(at, chu):
    return next(b for b in at.button if chu in b.label)


def con(at):
    return [m.value for m in at.markdown if m.value.startswith("#### Cần bạn xem")]


at = AppTest.from_file("app.py", default_timeout=30).run()
assert not at.exception and con(at) == ["#### Cần bạn xem: 3 việc"], con(at)
# chọn "Chưa ghi nhận" dị ứng: cảnh báo thuốc vẫn phải còn
assert "Tăng huyết áp" in nut(at, "THA 10 năm").help
nut(at, "Chưa ghi nhận").click().run()
assert any("trùng nhóm dị ứng" in m.value for m in at.markdown)
nut(at, "Làm lại từ đầu").click().run()
assert con(at) == ["#### Cần bạn xem: 3 việc"]
nut(at, "penicillin").click().run()
nut(at, "**52**").click().run()  # 52 kg -> ô BMI sai, phải hỏi
assert any("BMI < 20,5" in m.value for m in at.markdown) and len(con(at)) == 1
nut(at, "Làm lại từ đầu").click().run()
nut(at, "penicillin").click().run()
nut(at, "**62**").click().run()  # cân nặng đúng -> cảnh báo BMI tự hết
assert con(at) == ["#### Cần bạn xem: 1 việc"], con(at)
nut(at, "Cần đổi thuốc").click().run()
assert not at.exception and not con(at) and at.success
assert "trùng nhóm dị ứng (Cần đổi thuốc)" in nut(at, "Amoxicillin").label

at.selectbox[0].select_index(1).run()
assert not at.exception and con(at) == ["#### Cần bạn xem: 2 việc"], con(at)
nut(at, "**45**").click().run()
o = at.text_input[0]
o.input("abc")
nut(at, "Lưu").click().run()
assert con(at) and at.error  # chữ không được nhận vào ô số
at.text_input[0].input("38.5")
nut(at, "Lưu").click().run()
assert not at.exception and not con(at) and at.success

# chế độ AI, thay hàm gọi mạng bằng bản giả
goi = []


def gia(phieu, goi_moi=False):
    goi.append(1)
    if len(goi) == 1:
        raise loi.LoiAI("hết hạn mức (mã 429)")
    return [{"mo_hinh": "m", "nhom": "Thuốc đang dùng", "noi_dung": "amlodipin 5mg/ngày, metformin 1000mg/ngày", "nguon": [
        {"phieu": "PK-01", "muc": "Tiền sử bản thân", "trich": "amlodipin 5mg/ngày"},
        {"phieu": "PK-01", "muc": "Tiền sử bản thân", "trich": "metformin 1000mg/ngày"}]},
        {"mo_hinh": "m", "nhom": "Điều trị", "noi_dung": "Amoxicillin/clavulanat 1,2g", "nguon": [
            {"phieu": "TD-01", "muc": "Chỉ định", "trich": "Amoxicillin/clavulanat 1,2g"}]}]


loi.cau_hinh_ai, loi.trich_ai = lambda: ("Giả", "x", "http://x", ["mo-hinh"]), gia
at = AppTest.from_file("app.py", default_timeout=30).run()
assert not at.exception and "429" in at.warning[0].value and nut(at, "Tim đều")
nut(at, "**62**").click().run()
assert len(goi) == 1  # bấm nút khác không được gọi lại AI
nut(at, "Thử gọi AI lại").click().run()
assert not at.exception and len(goi) == 2 and "chưa tóm tắt đủ" in at.warning[0].value
assert "trùng nhóm dị ứng" in nut(at, "Amoxicillin/clavulanat 1,2g").label
assert any("chưa có đủ trong tóm tắt" in e.label for e in at.expander)
nut(at, "amlodipin").click().run()
assert not at.exception and any("<mark>metformin" in m.value for m in at.markdown)
print("Giao diện: đạt")
