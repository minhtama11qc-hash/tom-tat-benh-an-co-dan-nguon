"""Dùng AI soạn ca bệnh MÔ PHỎNG, rồi dùng code cài lỗi vào để biết chắc đáp án.

Chạy:  .venv\\Scripts\\python -X utf8 tao_ca.py      (ca đã có tệp thì bỏ qua, không ghi đè)
AI chỉ viết nội dung bệnh. Tên, tuổi, phòng, ô lặp giữa các phiếu và mọi lỗi đều do code điền.
Mọi ca tạo ra đều ghi "duyet": "" cho tới khi người có chuyên môn xem và điền tên vào.
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import loi

# tệp, tên ngắn, bệnh, giới, tuổi, dị ứng, lỗi cài vào, yêu cầu riêng về cách viết
CA = [
    ("ca03_copd", "đợt cấp COPD", "Đợt cấp bệnh phổi tắc nghẽn mạn tính (J44.1)", "Nam", 72, "", ["can_nang"], ""),
    ("ca04_suy_tim", "suy tim", "Suy tim (I50.9)", "Nữ", 66, "", ["spo2"], ""),
    ("ca05_tieu_chay", "tiêu chảy cấp", "Viêm dạ dày ruột nhiễm khuẩn (A09.0)", "Nữ", 35, "tôm (nổi mẩn)", ["tuoi"], ""),
    ("ca06_viem_mo_te_bao", "viêm mô tế bào", "Viêm mô tế bào cẳng chân phải (L03.1)", "Nam", 58,
     "penicillin (phù môi năm 2015)", ["di_ung"], ""),
    ("ca07_tang_duong_huyet", "tăng đường huyết", "Đái tháo đường type 2 chưa kiểm soát (E11.6)", "Nữ", 61, "", ["bmi"], ""),
    ("ca08_viem_tuy", "viêm tụy cấp", "Viêm tụy cấp (K85.9)", "Nam", 44, "", ["chan_doan", "bmi"],
     "Viết tắt nhiều như bác sĩ ghi vội (THA, ĐTĐ, NB, HA, BN, XN, TM)."),
    ("ca09_hen", "cơn hen phế quản", "Hen phế quản (J45.9)", "Nữ", 29, "", [], ""),
    ("ca10_viem_phoi_hit", "viêm phổi hít", "Viêm phổi do hít phải thức ăn (J69.0)", "Nam", 80, "", [],
     "Câu dài, nhiều bệnh nền và ít nhất 5 thuốc đang uống viết chung trong một câu."),
]
VAN_BAN = {  # khóa trong câu trả lời của AI -> (phiếu, ô)
    "ly_do_vao_vien": ("29/BV2", "Lý do vào viện"), "qua_trinh_benh_ly": ("29/BV2", "Quá trình bệnh lý"),
    "tien_su_ban_than": ("29/BV2", "Tiền sử bản thân"), "tien_su_gia_dinh": ("29/BV2", "Tiền sử gia đình"),
    "toan_than": ("29/BV2", "Toàn thân"), "cac_co_quan": ("29/BV2", "Các bộ phận"),
    "can_lam_sang": ("29/BV2", "Tóm tắt kết quả lâm sàng"), "da_xu_ly": ("29/BV2", "Đã xử lý"),
    "danh_gia_dau": ("44/BV2", "Đau"), "ho_hap": ("01/BV1", "Hô hấp"), "tieu_hoa": ("01/BV1", "Tiêu hóa"),
    "tiet_nieu": ("01/BV1", "Thận - Tiết niệu - Sinh dục"),
    "can_lam_sang_can_lam": ("01/BV1", "Các xét nghiệm cận lâm sàng cần làm"),
    "xet_nghiem_chi_dinh": ("16/BV2", "Yêu cầu xét nghiệm"), "xet_nghiem_ket_qua": ("16/BV2", "Kết quả xét nghiệm"),
    "can_thiep_dieu_duong": ("38/BV2", "Can thiệp điều dưỡng"), "dien_bien": ("36/BV2", "Diễn biến bệnh"),
    "chi_dinh_dieu_tri": ("36/BV2", "Chỉ định")}
SO_BANG_CHU = re.compile(r"\b(?:một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)\s+(?:ngày|giờ|tuần|tháng|năm|lít|viên|lần|gam|phẩy)\b"
                         r"|phần trăm|trên lít")
SINH_HIEU = ["Mạch", "Nhiệt độ", "Huyết áp", "Nhịp thở", "SpO2"]

CAU_LENH = """Bạn soạn ca bệnh HOÀN TOÀN HƯ CẤU để kiểm thử phần mềm tóm tắt bệnh án khoa Nội tại Việt Nam.
- Nội dung hợp lý về y khoa, các ô khớp nhau, văn phong ngắn như bác sĩ và điều dưỡng Việt Nam ghi. Mỗi câu kết thúc bằng dấu chấm.
- Không ghi tên người, bệnh viện, địa chỉ. Không ghi tuổi, cân nặng, chiều cao, dị ứng trong các ô văn bản.
- "tien_su_ban_than": bệnh nền kèm số năm và thuốc đang uống kèm liều, viết CHUNG trong câu.
- "xet_nghiem_ket_qua" gồm 2-4 kết quả có đơn vị, KHÔNG lặp lại chỉ số đã có ở "can_lam_sang".
- "xet_nghiem_chi_dinh" chỉ ghi xét nghiệm. X-quang, siêu âm, điện tim ghi ở "can_lam_sang_can_lam".
- "dien_bien" bắt đầu bằng giờ, ví dụ "09:00: ...", và khớp với sinh hiệu lần 3.
- KHÔNG dùng thuốc nhóm penicillin (penicillin, amoxicillin, ampicillin, piperacillin, oxacillin).
- Sinh hiệu 3 lần: cấp cứu, khám vào viện, theo dõi. Số thập phân của nhiệt độ dùng dấu chấm.
- MỌI con số viết bằng CHỮ SỐ kèm đơn vị viết tắt: "3 ngày", "2 lít/phút", "15,2 G/L", "0,9%". Không viết "ba ngày", "phần trăm".
- Mỗi thuốc ghi đủ tên và liều. Mỗi kết quả xét nghiệm ghi con số cụ thể, không ghi chung chung "tăng cao".
- "y_can_co": 10-14 ý một bản tóm tắt bắt buộc phải có. MỖI Ý CHỈ MỘT THỨ: một bệnh nền, một thuốc, một kết quả.
  Hai bệnh nền là hai ý, ba thuốc là ba ý. Phải có MỌI bệnh nền và MỌI thuốc đang uống.
  "tu_khoa": 1-2 cụm rất ngắn chép nguyên văn, cùng nằm trong MỘT câu, đủ riêng để nhận ra ý đó.
  Tốt: ["metformin", "850mg"], ["CRP", "78"], ["ran ẩm"]. Không dùng: "theo dõi", "tỉnh", "hỗ trợ", giờ giấc.
  Nhóm "Tiền sử" là bệnh nền; "Thuốc đang dùng" là thuốc uống trước khi vào viện;
  "Điều trị" là thuốc và chỉ định tại viện; "Cận lâm sàng" là kết quả xét nghiệm, chẩn đoán hình ảnh."""

# Người HOÀN TOÀN HƯ CẤU cho ca 1-10: họ tên, thân nhân. Địa chỉ và số điện thoại cố ý không có thật.
NGUOI = [("NGUYỄN VĂN BÌNH", "Con trai: Nguyễn Văn Khang"), ("TRẦN THỊ HẠNH", "Chồng: Phạm Văn Lộc"),
         ("LÊ VĂN THÀNH", "Con gái: Lê Thị Ngân"), ("PHẠM THỊ LAN", "Con trai: Đỗ Văn Quân"),
         ("HOÀNG THỊ MAI", "Chồng: Vũ Văn Sơn"), ("VŨ VĂN HÙNG", "Vợ: Bùi Thị Thảo"),
         ("ĐẶNG THỊ NGA", "Con gái: Ngô Thị Vân"), ("BÙI VĂN TUẤN", "Vợ: Lý Thị Yến"),
         ("ĐỖ THỊ PHƯƠNG", "Mẹ: Hồ Thị Cúc"), ("NGÔ VĂN PHÚC", "Con trai: Ngô Văn Tín")]


def hanh_chinh(i):
    """(họ tên, địa chỉ, thân nhân) giả của ca thứ i."""
    ten, than_nhan = NGUOI[i - 1]
    return ten, f"Số {i} đường Ví Dụ, phường Mô Phỏng", f"{than_nhan}, 0000 000 {i:03d} (số giả)"


def vat(**p):
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def mau():
    chu, so = {"type": "string"}, {"type": "number"}
    return vat(**{k: chu for k in VAN_BAN}, can_nang_kg=so, chieu_cao_cm=so,
               sinh_hieu={"type": "array", "items": vat(mach=so, nhiet_do=so, huyet_ap=chu, nhip_tho=so, spo2=so)},
               y_can_co={"type": "array", "items": vat(
                   nhom={"type": "string", "enum": [n for n in loi.NHOM if n != "Dị ứng"]},
                   tu_khoa={"type": "array", "items": chu})})


def hoi(benh, gioi, tuoi, rieng):
    _, khoa, url, cac_mo_hinh = loi.cau_hinh_ai()
    for m in cac_mo_hinh:
        try:
            tra = loi._goi(url, khoa, {
                "model": m, "reasoning_effort": "low",
                "response_format": {"type": "json_schema", "json_schema": {"name": "ca", "strict": True, "schema": mau()}},
                "messages": [{"role": "system", "content": CAU_LENH},
                             {"role": "user", "content": f"Bệnh chính: {benh}. {gioi}, {tuoi} tuổi. {rieng}"}]})
            return json.loads(tra["choices"][0]["message"]["content"]), m
        except loi.LoiAI as e:
            if not e.tam_thoi or m == cac_mo_hinh[-1]:
                raise


def dung(ten, benh, gioi, tuoi, di_ung, d, i):
    """Ghép 8 phiếu nhất quán từ nội dung AI viết. Để trống vài ô như ngoài thực tế."""
    ho_ten, dia_chi, than_nhan = hanh_chinh(i)
    nguoi = {"Họ và tên": ho_ten, "Tuổi": str(tuoi), "Giới tính": gioi}
    du = f"Có: {di_ung}" if di_ung else "Không"
    cho = {"Phòng": f"3{tuoi % 9 + 1:02d}", "Giường": f"{tuoi % 4 + 1:02d}"}
    cn = f"{d['can_nang_kg']:g}"
    sh = [dict(zip(SINH_HIEU, (f"{s['mach']:g}", f"{s['nhiet_do']:g}", s["huyet_ap"], f"{s['nhip_tho']:g}", f"{s['spo2']:g}")))
          for s in d["sinh_hieu"]]
    v = {}
    for k, (ma, muc) in VAN_BAN.items():
        v.setdefault(ma, {})[muc] = " ".join(d[k].split())
    kham, khoa = v["29/BV2"], {"Khoa": "Nội tổng hợp"}
    bmi = f"{d['can_nang_kg'] / (d['chieu_cao_cm'] / 100) ** 2:.1f}"
    p = {
        "39/BV2": {**nguoi, "Lý do vào viện": kham["Lý do vào viện"], **sh[0], "BMI": bmi, "Dị ứng": du,
                   "Kết quả phân loại mức độ cấp cứu": ""},
        "29/BV2": {**nguoi, **khoa, **{k: x for k, x in sh[1].items() if k != "SpO2"}, "Cân nặng (kg)": cn,
                   "Chẩn đoán": benh, **kham},
        "40/BV2": {**nguoi, **khoa, "Địa chỉ": dia_chi,
                   "Thân nhân cần báo tin": than_nhan, "Thẻ BHYT": "Có", "Giấy chuyển viện": "Không"},
        "44/BV2": {**nguoi, "Chuyển từ": "Khoa Cấp cứu", **khoa, "Chẩn đoán": benh, "Dị ứng": du, **v["44/BV2"]},
        "01/BV1": {**nguoi, **khoa, "Giường": "", "Dị ứng": du, "Cân nặng (kg)": cn, "Chẩn đoán": benh, **v["01/BV1"]},
        "16/BV2": {**nguoi, **khoa, "Phòng": "", "Giường": "", "Chẩn đoán": benh, **v["16/BV2"]},
        "38/BV2": {**nguoi, **khoa, **cho, "Dị ứng": "", "Chẩn đoán": benh, **sh[2], "BMI": bmi, **v["38/BV2"]},
        "36/BV2": {**nguoi, **khoa, **cho, "Chẩn đoán": benh, **v["36/BV2"]},
    }
    y = [[x["nhom"], x["tu_khoa"]] for x in d["y_can_co"]]
    if di_ung:
        y.append(["Dị ứng", [di_ung.split(" (")[0]]])
    return {"ten": ten, "nguon": "", "duyet": "", "phieu": p, "dap_an": {"y": y, "canh_bao": []}}


def soat(ca, d):
    """Lỗi trong nội dung AI viết (chưa cài lỗi). Không dùng canh_bao của app để lọc, tránh chỉ giữ ca app làm đúng."""
    xau = []
    chu = loi.chuan(" ".join(x for o in ca["phieu"].values() for x in o.values()))
    if len(d["sinh_hieu"]) != 3:
        xau.append("không đủ 3 lần sinh hiệu")
    for s in d["sinh_hieu"]:
        if not (35 <= s["nhiet_do"] <= 42 and 60 <= s["spo2"] <= 100 and 30 <= s["mach"] <= 200 and "/" in s["huyet_ap"]):
            xau.append(f"sinh hiệu lạ {s}")
    if not (30 <= d["can_nang_kg"] <= 120 and 140 <= d["chieu_cao_cm"] <= 190):
        xau.append("cân nặng hoặc chiều cao lạ")
    if any(t in chu for t in loi.NHOM_THUOC["penicillin"] if t != "penicillin"):
        xau.append("có thuốc nhóm penicillin")
    if SO_BANG_CHU.search(chu):
        xau.append(f"viết số bằng chữ: {SO_BANG_CHU.search(chu).group()}")
    cau = [loi.chuan(c) for o in ca["phieu"].values() for x in o.values() for c in loi.tach_cau(x)]
    # bỏ ý trùng và ý có từ khóa không cùng nằm trong một câu của phiếu
    y = {json.dumps([n, k], ensure_ascii=False): [n, k] for n, k in ca["dap_an"]["y"]
         if 1 <= len(k) <= 2 and any(all(loi.chuan(x) in c for x in k) for c in cau)}
    ca["dap_an"]["y"] = list(y.values())
    if sum(n == "Tiền sử" for n, _ in y.values()) < 1 or sum(n == "Thuốc đang dùng" for n, _ in y.values()) < 1:
        xau.append("đáp án thiếu bệnh nền hoặc thuốc đang uống")
    if len(y) < 9:
        xau.append("quá ít ý khớp với phiếu")
    return xau


def cai_loi(ca, cac_loi):
    p, cb = ca["phieu"], ca["dap_an"]["canh_bao"]
    for x in cac_loi:
        if x == "can_nang":  # gõ nhầm hàng chục
            p["01/BV1"]["Cân nặng (kg)"] = f"{float(p['01/BV1']['Cân nặng (kg)']) + 10:g}"
            cb.append("Cân nặng không khớp")
        elif x == "bmi":
            p["38/BV2"]["BMI"] = f"{float(p['38/BV2']['BMI']) + 10:.1f}"
            cb.append("BMI không khớp")
        elif x == "spo2":  # rơi mất một chữ số
            p["38/BV2"]["SpO2"] = p["38/BV2"]["SpO2"][0]
            cb.append("SpO2 bất thường")
        elif x == "tuoi":  # đảo hai chữ số
            p["44/BV2"]["Tuổi"] = p["44/BV2"]["Tuổi"][::-1]
            cb.append("Tuổi không khớp")
        elif x == "di_ung":
            p["44/BV2"]["Dị ứng"], p["38/BV2"]["Dị ứng"] = "", "Chưa ghi nhận"
            p["36/BV2"]["Chỉ định"] += " Ampicillin/sulbactam 1,5g tiêm tĩnh mạch mỗi 6 giờ."
            ca["dap_an"]["y"].append(["Điều trị", ["ampicillin", "1,5g"]])
            cb += ["Dị ứng không khớp", "Thuốc trùng nhóm dị ứng"]
        elif x == "chan_doan":
            p["38/BV2"]["Chẩn đoán"] = "Viêm dạ dày (K29.7)"
            cb.append("Chẩn đoán không khớp")


def tao(muc):
    i, (tep, ngan, benh, gioi, tuoi, di_ung, cac_loi, rieng) = muc
    dich = loi.GOC / "ca" / f"{tep}.json"
    if dich.exists():
        return f"{tep}: đã có, bỏ qua"
    ly_do = ""
    for _ in range(4):
        try:
            d, m = hoi(benh, gioi, tuoi, rieng)
            # "hai viên" -> "2 viên"; số lớn hơn 10 viết bằng chữ thì soat() sẽ loại
            d = json.loads(re.sub(r"(?i)\b(một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)(?= (?:ngày|giờ|tuần|tháng|năm|lít|viên|lần)\b)",
                                  lambda k: loi.SO_CHU[k.group().lower()], json.dumps(d, ensure_ascii=False)))
            ca = dung(f"Ca {i} – {gioi} {tuoi} tuổi, {ngan}", benh, gioi, tuoi, di_ung, d, i)
            xau = soat(ca, d)
        except loi.LoiAI as e:
            ly_do = str(e)
            continue
        except (KeyError, ValueError, TypeError, IndexError) as e:
            ly_do = f"sai định dạng {e!r}"
            continue
        if not xau:
            cai_loi(ca, cac_loi)
            ca["nguon"] = f"AI soạn ({m}), code cài lỗi"
            dich.write_text(json.dumps(ca, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            return f"{tep}: xong ({m}), {len(ca['dap_an']['y'])} ý, lỗi cài: {ca['dap_an']['canh_bao'] or 'không'}"
        ly_do = "; ".join(xau)
    return f"{tep}: CHƯA ĐƯỢC, {ly_do}"


if __name__ == "__main__":
    if not loi.cau_hinh_ai():
        sys.exit("Chưa có khóa trong khoa_api.env")
    with ThreadPoolExecutor(3) as nhom:
        for kq in nhom.map(tao, enumerate(CA, 3)):
            print(kq, flush=True)
