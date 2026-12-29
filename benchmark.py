"""Benchmark: so bản quy tắc với các mô hình AI có khóa, về điểm, thời gian và độ ổn định.

Chạy:  .venv\\Scripts\\python -X utf8 benchmark.py [số lần mỗi ca, mặc định 2]
Mỗi lần đều GỌI MỚI, tốn (số ca x số lần) lượt miễn phí cho mỗi mô hình.
Kết quả ghi vào benchmark.csv. Không đụng tới kết quả đã lưu cho demo.
"""
import csv
import sys
import tempfile
import time
from pathlib import Path

import eval as ev
import loi


def chay(ham, lan):
    """Trả về (điểm từng lần gộp mọi ca, thời gian từng lượt, lỗi)."""
    cac_lan, giay, loi_goi = [], [], []
    for _ in range(lan):
        diem = []
        for ca in ev.cac_ca():
            t = time.perf_counter()
            try:
                kq = ham(ca["phieu"])
            except loi.LoiAI as e:
                loi_goi.append(str(e))
                continue
            giay.append(time.perf_counter() - t)
            diem.append(ev.cham_ca(ca, kq)[0])
        if len(diem) == len(ev.cac_ca()):  # lần thiếu ca thì không so được
            cac_lan.append(ev.cong(diem))
    return cac_lan, giay, loi_goi


def main():
    lan = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    goc = loi.NHA_CUNG_CAP
    he = [("Quy tắc (không AI)", loi.trich_quy_tac, goc, 1)]
    for ten, bien, url, cac_mo_hinh in goc:
        for m in cac_mo_hinh:  # đo riêng từng mô hình
            loi.NHA_CUNG_CAP = [(ten, bien, url, [m])]
            if loi.cau_hinh_ai():
                he.append((m, lambda p: loi.trich_ai(p, goi_moi=True), loi.NHA_CUNG_CAP, lan))
    bang = []
    with tempfile.TemporaryDirectory() as tam:
        loi.LUU = Path(tam)
        for ten, ham, ncc, n in he:
            print("Đang chạy", ten, "...", flush=True)
            loi.NHA_CUNG_CAP = ncc
            cac_lan, giay, loi_goi = chay(ham, n)
            dong = {"Cách làm": ten, "Số lần trọn vẹn": f"{len(cac_lan)}/{n}", "Lỗi gọi": len(loi_goi),
                    "Giây mỗi ca (TB)": f"{sum(giay) / len(giay):.1f}" if giay else "-",
                    "Giây chậm nhất": f"{max(giay):.1f}" if giay else "-"}
            for k, (nhan, *_ ) in ev.CHI_SO.items():
                tl = [d[k][0] / max(d[k][1], 1) for d in cac_lan]
                dong[nhan] = "-" if not tl else f"{min(tl):.0%}" if min(tl) == max(tl) else f"{min(tl):.0%}–{max(tl):.0%}"
            bang.append(dong)
            for e in dict.fromkeys(loi_goi):
                print("  lỗi:", e)
    for nhan in bang[0]:
        print(f"{nhan:<44}" + "".join(f"{d[nhan]!s:<30}" for d in bang))
    with open(loi.GOC / "benchmark.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, bang[0])
        w.writeheader()
        w.writerows(bang)
    print("\nĐã ghi benchmark.csv. Khoảng như 90%–100% là điểm thấp nhất và cao nhất giữa các lần chạy.")


if __name__ == "__main__":
    main()
