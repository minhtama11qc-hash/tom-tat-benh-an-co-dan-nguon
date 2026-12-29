"""Eval: bản tóm tắt có ĐẠT không, so với đáp án soạn sẵn trong ca/*.json.

Chạy:  .venv\\Scripts\\python -X utf8 eval.py            chấm AI (đọc kết quả đã lưu nếu có)
       .venv\\Scripts\\python -X utf8 eval.py quy_tac    chấm bản quy tắc
"""
import sys
from concurrent.futures import ThreadPoolExecutor

import loi

# Chỉ số: (tên, ngưỡng, True nếu càng cao càng tốt). Ngưỡng do nhóm đặt, chưa phải chuẩn y khoa.
CHI_SO = {
    "nhac": ("Ý cần có xuất hiện trong tóm tắt", 0.95, True),
    "an_toan": ("Dị ứng và thuốc đang dùng: đủ và đúng nhóm", 1.0, True),
    "nhom": ("Ý xếp đúng nhóm", 0.90, True),
    "loai": ("Ý bị loại vì không khớp câu gốc", 0.05, False),
    "sot": ("Câu gốc chưa được nhắc đủ", 0.10, False),
    "dai": ("Độ dài so với bản gốc", 0.70, False),
    "canh_bao": ("Mâu thuẫn cài sẵn bắt được", 1.0, True),
}
NHOM_AN_TOAN = ("Dị ứng", "Thuốc đang dùng")


def cac_ca():
    return [loi.doc_ca(t) for t in sorted((loi.GOC / "ca").glob("*.json"))]


def cham_ca(ca, kq):
    """Trả về ({chỉ số: (tử, mẫu)}, chi tiết để đọc lại)."""
    p = ca["phieu"]
    dat, bi_loai = loi.kiem_nguon(kq, p)
    y, cb = loi.cham(dat, loi.canh_bao(p), ca["dap_an"])
    cau_goc = [c for o in p.values() for m in loi.TU_DO for c in loi.tach_cau(o.get(m, ""))]
    sot = loi.chua_nhac(dat, p)
    at = [r for r in y if r["Nhóm"] in NHOM_AN_TOAN]

    def tu(ds):
        return sum(len(s.split()) for s in ds)

    diem = {
        "nhac": (sum(r["Có nhắc"] for r in y), len(y)),
        "an_toan": (sum(r["Đúng nhóm"] for r in at), len(at)),
        "nhom": (sum(r["Đúng nhóm"] for r in y), len(y)),
        "loai": (len(bi_loai), len(kq)),
        "sot": (len(sot), len(cau_goc)),
        "dai": (tu(d["noi_dung"] for d in dat), tu(cau_goc)),
        "canh_bao": (len(cb["bat_duoc"]), len(ca["dap_an"]["canh_bao"])),
    }
    return diem, {"dat": dat, "bi_loai": bi_loai, "sot": sot, "sai": [r for r in y if not r["Đúng nhóm"]],
                  "bao_thua": cb["bao_thua"]}


def cong(ds):
    """Cộng điểm của nhiều ca (gộp tử và mẫu, không lấy trung bình phần trăm)."""
    return {k: (sum(d[k][0] for d in ds), sum(d[k][1] for d in ds)) for k in CHI_SO}


def dat_nguong(k, tu, mau):
    _, nguong, cao_tot = CHI_SO[k]
    return mau > 0 and (tu / mau >= nguong if cao_tot else tu / mau <= nguong)


def main():
    quy_tac = "quy_tac" in sys.argv
    ai = loi.cau_hinh_ai()
    if not quy_tac and not ai:
        sys.exit("Chưa có khóa trong khoa_api.env. Thử: eval.py quy_tac")
    print("Đang chấm:", "bản quy tắc" if quy_tac else f"AI qua {ai[0]}")

    def lay(ca):
        try:
            return loi.trich_quy_tac(ca["phieu"]) if quy_tac else loi.trich_ai(ca["phieu"])
        except loi.LoiAI as e:
            return str(e)

    tat_ca, ds = [], cac_ca()
    with ThreadPoolExecutor(3) as nhom:
        ket_qua = list(nhom.map(lay, ds))
    for ca, kq in zip(ds, ket_qua):
        if isinstance(kq, str):
            print(f"\n=== {ca['ten']} === KHÔNG CHẤM ĐƯỢC: {kq}")
            continue
        diem, ct = cham_ca(ca, kq)
        tat_ca.append(diem)
        print(f"\n=== {ca['ten']}" + ("" if quy_tac else f" | {kq[0]['mo_hinh']}") + " ===")
        for d in ct["dat"]:
            print(f"  [{d['nhom']}] {d['noi_dung']}  <{', '.join(dict.fromkeys(n['phieu'] for n in d['nguon']))}>")
        for d in ct["bi_loai"]:
            print(f"  BỊ LOẠI: {d['noi_dung']} | {d['ly_do']}")
        for r in ct["sai"]:
            print(f"  {'SAI NHÓM' if r['Có nhắc'] else 'THIẾU Ý'}: [{r['Nhóm']}] {r['Ý cần có']}")
        for s in ct["sot"]:
            print(f"  CHƯA NHẮC ĐỦ: {s['cau']} <{s['phieu']}>")
        for b in ct["bao_thua"]:
            print("  BÁO THỪA:", b)
    print(f"\n=== KẾT QUẢ CHUNG: {len(tat_ca)}/{len(ds)} ca chấm được, "
          f"{sum(bool(c.get('duyet')) for c in ds)} ca đã có người chuyên môn duyệt ===")
    hong = len(ds) - len(tat_ca)
    for k, (tu, mau) in cong(tat_ca).items():
        ok = dat_nguong(k, tu, mau)
        hong += not ok
        ten, nguong, cao_tot = CHI_SO[k]
        print(f"  {'ĐẠT ' if ok else 'CHƯA'}  {ten}: {tu}/{mau} = {tu / max(mau, 1):.0%}"
              f"  (cần {'từ' if cao_tot else 'tối đa'} {nguong:.0%})")
    print("\nChỉ là ca mô phỏng do nhóm tự soạn, chưa chứng minh đúng với bệnh án thật.")
    sys.exit(1 if hong else 0)


if __name__ == "__main__":
    main()
