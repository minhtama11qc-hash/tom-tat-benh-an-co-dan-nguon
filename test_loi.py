"""Chạy: .venv/Scripts/python -X utf8 test_loi.py"""
import json
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import loi

for tep in ("ca/ca01_viem_phoi.json", "ca/ca02_tiet_nieu.json"):
    ca = loi.doc_ca(tep)
    dat, loai = loi.kiem_nguon(loi.trich_quy_tac(ca["phieu"]), ca["phieu"])
    assert not loai and not loi.chua_nhac(dat, ca["phieu"])
    y, cb = loi.cham(dat, loi.canh_bao(ca["phieu"]), ca["dap_an"])
    assert not cb["sot"] and not cb["bao_thua"], cb
    print(tep, "| có nhắc", sum(r["Có nhắc"] for r in y), "| đúng nhóm", sum(r["Đúng nhóm"] for r in y), "/", len(y))

# ô dị ứng đang mâu thuẫn thì không được tự điền
p = loi.doc_ca("ca/ca01_viem_phoi.json")["phieu"]
o = {(r["Phiếu"], r["Ô trống"]): r for r in loi.o_trung(p)}
assert o["CS-02", "Dị ứng"]["Đề xuất"] == ""
assert len(p) == 8 and o["CD-02", "Phòng"]["Đề xuất"] == "305"
assert sum(c["loai"] == "Thuốc trùng nhóm dị ứng" for c in loi.canh_bao(p)) == 1
assert o["DD-03", "Phòng"]["Đề xuất"] == "305"


# kiểm tra câu gốc loại được dữ kiện bịa, đổi số, mất phủ định, thêm phủ định, sai phiếu
def dk(nd, *nguon):
    return {"nhom": "Tiền sử", "noi_dung": nd, "nguon": [dict(zip(("phieu", "muc", "trich"), n)) for n in nguon]}


TS = "Tiền sử bản thân"
xau = [dk("Dị ứng aspirin", ("PK-01", "Dị ứng", "aspirin")),
       dk("amlodipin 10mg", ("PK-01", TS, "amlodipin 5mg/ngày")),
       dk("Phù", ("PK-01", "Toàn thân", "không phù")),
       dk("Không THA", ("PK-01", TS, "THA 10 năm")),
       dk("Paracetamol, losartan", ("PK-01", "Đã xử lý", "Paracetamol 1g")),  # thuốc không có trong câu trích
       dk("THA", ("XX-99", TS, "THA 10 năm")), dk("THA")]
dat, loai = loi.kiem_nguon(xau, p)
assert not dat and len(loai) == len(xau)
tot = [dk("Khó thở tăng 2 ngày nay", ("PK-01", "Quá trình bệnh lý", "Hai ngày nay khó thở tăng khi đi lại")),
       dk("Sốt 38,1 độ, không phù", ("TD-01", "Diễn biến", "Còn sốt 38,1 độ"), ("PK-01", "Toàn thân", "không phù"))]
assert len(loi.kiem_nguon(tot, p)[0]) == 2
# bỏ sót: chỉ trích nửa câu, hoặc trích cả câu mà bỏ mất liều thuốc, đều phải báo
cau = "THA 10 năm, đang uống amlodipin 5mg/ngày."
for d in (dk("THA 10 năm", ("PK-01", TS, "THA 10 năm")), dk("THA 10 năm", ("PK-01", TS, cau))):
    assert cau in [s["cau"] for s in loi.chua_nhac([d], p)]
vat = cau + " ĐTĐ type 2 6 năm, đang uống metformin 1000mg/ngày."
d = [dk("THA 10 năm, ĐTĐ type 2 6 năm", ("PK-01", TS, vat)),
     dk("amlodipin 5mg/ngày, metformin 1000mg/ngày", ("PK-01", TS, vat[len("THA 10 năm,"):]))]
assert not [s for s in loi.chua_nhac(d, p) if s["muc"] == TS]  # trích vắt qua hai câu không bị báo oan
assert len(loi.chua_nhac([], p)) > 10


# đường gọi API, thử với máy chủ giả
class Gia(BaseHTTPRequestHandler):
    ma, goi = 200, []

    def do_POST(self):
        goi = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Gia.goi.append((self.path, self.headers["Authorization"], goi))
        kq = [{"nhom": "Bệnh sử", "noi_dung": v, "nguon": [{"phieu": ma, "muc": k, "trich": v}]}
              for ma, o in json.loads(goi["messages"][1]["content"]).items() for k, v in o.items()]
        self.send_response(503 if goi["model"] == "ban" else Gia.ma)
        self.end_headers()
        self.wfile.write(json.dumps({"choices": [{"message": {"content": json.dumps({"du_kien": kq})}}]}).encode())

    def log_message(self, *a):
        pass


sv = HTTPServer(("127.0.0.1", 0), Gia)
threading.Thread(target=sv.serve_forever, daemon=True).start()
with tempfile.TemporaryDirectory() as tm:
    loi.LUU, loi.TEP_KHOA = Path(tm) / "luu", Path(tm) / "khoa.env"
    loi.TEP_KHOA.write_text("# ghi chú\nGEMINI_API_KEY=\nTHU_KEY = 'abc'\n", encoding="utf-8")
    loi.NHA_CUNG_CAP = [("Thử", "THU_KEY", f"http://127.0.0.1:{sv.server_port}/v1", ["ban", "mo-hinh-thu"])]
    dat, loai = loi.kiem_nguon(loi.trich_ai(p), p)
    assert [g[2]["model"] for g in Gia.goi] == ["ban", "mo-hinh-thu"]  # mô hình bận thì đổi mô hình
    assert dat and not loai and not loi.chua_nhac(dat, p), loai
    duong, xac_thuc, goi = Gia.goi[0]
    assert duong == "/v1/chat/completions" and xac_thuc == "Bearer abc"
    assert "MÔ PHỎNG" not in json.dumps(goi, ensure_ascii=False).upper()  # không gửi tên, địa chỉ
    loi.trich_ai(p)
    assert len(Gia.goi) == 2  # lần sau đọc kết quả đã lưu
    for ma in (401, 429):
        Gia.ma = ma
        try:
            loi.trich_ai(p, goi_moi=True)
            raise AssertionError("phải báo lỗi")
        except loi.LoiAI as e:
            assert str(ma) in str(e) and "abc" not in str(e)
print("Tất cả kiểm tra đều đạt")
