"""Bấm thử giao diện nhiều khung: xử lý hết ca 1, ca 2, phóng to từng khung, mở mọi ca."""
import html
import os
import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

import loi

loi.TEP_KHOA = Path("khong-co-tep-nay")  # luôn thử bản quy tắc, không gọi mạng
for _, bien, _, _ in loi.NHA_CUNG_CAP:
    os.environ.pop(bien, None)


def nut(at, chu, thu=0):
    return [b for b in at.button if chu in b.label][thu]


def co(at, chu):
    return any(chu in m.value for m in [*at.markdown, *at.subheader])


def mo_app(trang="Nhìn nhanh"):
    at = AppTest.from_file("app_khung.py", default_timeout=30)
    at.session_state["trang_lon"] = trang
    return at.run()


def con(at):
    n = next(m.value for m in at.markdown if m.value.startswith("**Cần kiểm tra**"))
    return int(n.split("(")[1].rstrip(")")) if "(" in n else 0


def tai(at):
    return at.get("download_button")[0]


at = mo_app()
assert not at.exception and con(at) == 3 and co(at, "Theo dõi |") and co(at, "Dị ứng: các phiếu ghi khác nhau")
assert tai(at).proto.disabled and "chưa xem" in nut(at, "Amoxicillin").label
nut(at, "Để sau").click().run()
assert con(at) == 3 and co(at, "Thuốc có thể trùng")  # để sau thì sang việc kế, không mất việc
nut(at, "Để sau").click().run()
nut(at, "Để sau").click().run()
assert co(at, "Dị ứng: các phiếu ghi khác nhau")
# chọn "Chưa ghi nhận" dị ứng: cảnh báo thuốc vẫn phải còn
nut(at, "**Chưa ghi nhận**").click().run()
assert co(at, "Dị ứng: **Chưa ghi nhận**") and co(at, "Thuốc có thể trùng")
nut(at, "Chọn lại").click().run()
assert con(at) == 3
for _ in range(3):
    if co(at, "Dị ứng: các phiếu"):
        nut(at, "**Có: penicillin").click().run()
    elif co(at, "Cân nặng (kg): các phiếu"):
        nut(at, "**52**").click().run()  # 52 kg -> ô BMI sai, phải hỏi
    else:
        nut(at, "Cần bác sĩ xem lại").click().run()
assert not at.exception and con(at) == 1 and co(at, "Ô BMI không khớp")
nut(at, "Sửa thành “Có”").click().run()
assert not at.exception and con(at) == 0 and not tai(at).proto.disabled
assert "Cần bác sĩ xem lại thuốc" in nut(at, "Amoxicillin").label
assert nut(at, "Tăng huyết áp (THA) 10 năm")
nut(at, "Phổi phải nghe ran nổ").click().run()
assert co(at, "<mark>") and co(at, "**Thuật ngữ**\n- **Ran nổ**: ")
nut(at, "Tăng huyết áp (THA) 10 năm").click().run()
assert co(at, "**Viết tắt y khoa**\n- **THA**: ")

# phóng to từng khung rồi thu nhỏ
for i in range(7):
    nut(at, "Phóng to", i).click().run()
    assert not at.exception and not [b for b in at.button if b.label == "Phóng to"]
    nut(at, "Thu nhỏ").click().run()
    assert not at.exception and len([b for b in at.button if b.label == "Phóng to"]) == 7

# Tổng quan: số đếm theo phiếu, đổi theo việc đã quyết định; đi lại giữa các trang không mất người đang xem
def the_so(at):
    return [int(re.search(r"<b>(\d+)</b>", m.value).group(1)) for m in at.markdown if "class='the_so'" in m.value]


tq = mo_app("Tổng quan khoa")
cac_goc = [loi.doc_ca(t)["phieu"] for t in sorted(Path("ca").glob("*.json"))]
co_loi = [g for g in cac_goc if loi.canh_bao(g)]
assert not tq.exception and the_so(tq)[:3] == [len(cac_goc), len(co_loi), 2], the_so(tq)
truoc = the_so(tq)[3]
tq.button(key=next(b.key for b in tq.button if b.key and b.key.startswith("mo_chuong_Ca 6"))).click().run()
assert not tq.exception and tq.selectbox[0].value.startswith("Ca 6")
nut(tq, "**Có: penicillin").click().run()
tq.button(key="menu_Tổng quan khoa").click().run()
assert not tq.exception and the_so(tq)[3] == truoc - 1
tq.button(key="menu_Nhìn nhanh").click().run()
assert tq.selectbox[0].value.startswith("Ca 6") and con(tq) == 1
for trang in ("Bệnh nhân", "Thuốc", "Báo cáo"):
    tq.button(key=f"menu_{trang}").click().run()
    assert not tq.exception, trang
tq.text_input(key="tim").input("metformin").run()
assert not tq.exception and co(tq, "Tìm thấy 6 người bệnh"), [m.value for m in tq.markdown if "Tìm thấy" in m.value]

# tab 8 phiếu gốc: đủ mọi ô của mọi phiếu, nguyên văn, có tô chỗ đã tóm tắt
at.button(key="menu_Phiếu nguồn").click().run()
bang = [m.value for m in at.markdown if "class='phieu'" in m.value]
goc = loi.doc_ca("ca/ca01_viem_phoi.json")["phieu"]
assert not at.exception and len(bang) == len(goc) == 8
for o, b in zip(goc.values(), sorted(bang, key=lambda b: [list(p) for p in goc.values()].index(re.findall("class='o'>(.*?)</td>", b.replace("&lt;", "<"))))):
    chu = html.unescape(re.sub("<[^>]+>", "", b))
    assert b.count("<tr>") == len(o) and all(v in chu for v in o.values())
assert any("class='da'" in b for b in bang)
at.button(key="menu_Nhìn nhanh").click().run()

# trang tổng quan ca bệnh: mở app là thấy; tích “Đã kiểm tra”, chỗ ghi lệch chọn xong thì mục đó phải xem lại
cb = AppTest.from_file("app_khung.py", default_timeout=30).run()


def noi_dung(at):
    return [m.value for m in at.markdown if "class='noi_dung'" in m.value]


def the(at, nhan):
    return next(re.search("<b>(.*?)</b><span>(.*?)</span>", m.value).groups() for m in at.markdown if f"<small>{nhan}</small>" in m.value)


n_muc = len(cb.checkbox)
assert not cb.exception and n_muc == len(noi_dung(cb)) == int(the(cb, "Mục có dữ liệu nguồn")[0]) and the(cb, "Cần xác minh")[0] == "3"
assert all("Xem nguồn" in b or "chưa có đủ" in b for b in noi_dung(cb)) and "trùng nhóm dị ứng" in "".join(noi_dung(cb))
assert all(b.proto.disabled for b in cb.get("download_button"))
for i in range(n_muc):
    cb.checkbox[i].check().run()
assert the(cb, "Trạng thái") == ("Đang duyệt", f"đã kiểm tra {n_muc}/{n_muc} mục")  # còn chỗ lệch thì chưa xong
nut(cb, "**Có: penicillin").click().run()
assert not cb.exception and the(cb, "Cần xác minh")[0] == "2" and the(cb, "Trạng thái")[1] == f"đã kiểm tra {n_muc - 1}/{n_muc} mục"
cb.button(key="menu_Biểu mẫu tiếp nhận").click().run()
assert not cb.exception and any("class='nhap'" in m.value for m in cb.markdown)
cb.button(key="menu_Tổng quan ca bệnh").click().run()
assert sum(c.value for c in cb.checkbox) == n_muc - 1  # sang trang khác rồi quay lại không mất dấu tích
for i in range(len(cb.selectbox[0].options)):
    cb.selectbox[0].select_index(i).run()
    assert not cb.exception, i

# ca 2: số gõ nhầm; chữ không được nhận vào ô số
at.selectbox[0].select_index(1).run()
assert not at.exception and con(at) == 2 and co(at, "**385** gõ nhầm?")
nut(at, "**45**").click().run()
at.text_input[0].input("abc")
nut(at, "Lưu").click().run()
assert con(at) == 1 and at.error
at.text_input[0].input("38.5")
nut(at, "Lưu").click().run()
assert not at.exception and con(at) == 0

for i in range(len(at.selectbox[0].options)):
    at.selectbox[0].select_index(i).run()
    assert not at.exception, i

# AI lỗi thì báo và không tự gọi lại; bấm thử lại thì gọi
goi = []


def gia(phieu, goi_moi=False):
    goi.append(1)
    if len(goi) == 1:
        raise loi.LoiAI("hết hạn mức (mã 429)")
    return [{"mo_hinh": "m", "nhom": "Điều trị", "noi_dung": "Cấy đờm", "nguon": [
        {"phieu": "TD-01", "muc": "Chỉ định", "trich": "Cấy đờm"}]}]


loi.cau_hinh_ai, loi.trich_ai = lambda: ("Giả", "x", "http://x", ["mo-hinh"]), gia
at = mo_app()
assert not at.exception and "429" in at.info[0].value and len(goi) == 1
nut(at, "Thử gọi AI lại").click().run()
assert not at.exception and len(goi) == 2 and co(at, "còn thiếu") and co(at, "amlodipin")

# thuốc trùng (paracetamol) chỉ ghi ở khung điều trị và nói rõ là dùng trước vào viện; thuốc không trùng ở lại chỗ cũ
def y(nhom, dong, *nguon):
    return {"mo_hinh": "m", "nhom": nhom, "noi_dung": dong, "nguon": [dict(zip(("phieu", "muc", "trich"), n)) for n in nguon]}


loi.trich_ai = lambda phieu, goi_moi=False: [
    y("Thuốc đang dùng", "paracetamol 500mg, amlodipin 5mg/ngày", ("PK-01", "Quá trình bệnh lý", "paracetamol 500mg"),
      ("PK-01", "Tiền sử bản thân", "amlodipin 5mg/ngày")),
    y("Điều trị", "Paracetamol 1g truyền tĩnh mạch", ("PK-01", "Đã xử lý", "Paracetamol 1g truyền tĩnh mạch"))]
at = mo_app()
nhan = [b.label for b in at.button if "5mg" in b.label or "500mg" in b.label]
assert not at.exception and nhan == ["• Amlodipin 5mg/ngày", "• Trước vào viện: paracetamol 500mg"], nhan
print("Giao diện nhiều khung: đạt")
