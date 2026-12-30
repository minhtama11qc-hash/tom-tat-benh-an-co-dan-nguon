"""Giao diện nhiều khung: bác sĩ nhìn nhanh cả ca trên một màn hình. Dùng chung lõi loi.py với app.py."""
import base64
import copy
import hashlib
import html
import json
import re
from datetime import datetime
from itertools import groupby
from pathlib import Path

import streamlit as st

import loi

GOC = Path(__file__).parent
TEN = {"PK-04": "Phiếu cấp cứu", "HC-02": "Giấy nhập viện", "CD-02": "Phiếu xét nghiệm",
       "PK-01": "Phiếu khám vào viện", "PK-07": "Phiếu điều dưỡng", "DD-03": "Phiếu dinh dưỡng",
       "CS-02": "Phiếu chăm sóc", "TD-01": "Phiếu điều trị"}
SINH_HIEU = {"Mạch": "Mạch (lần/phút)", "Nhiệt độ": "Nhiệt độ (°C)", "Huyết áp": "Huyết áp (mmHg)",
             "Nhịp thở": "Nhịp thở (lần/phút)", "SpO2": "SpO2, oxy trong máu (%)"}
LUC_DO = {"PK-04": "Cấp cứu", "PK-01": "Vào viện", "CS-02": "Theo dõi"}
O_SO = ["Tuổi", "Cân nặng (kg)", "Chiều cao (cm)", *loi.KHOANG]
VIET_DU = {"THA": "tăng huyết áp (THA)", "ĐTĐ": "đái tháo đường (ĐTĐ)", "BC": "Bạch cầu (BC)"}
THUOC = "Thuốc trùng nhóm dị ứng"

st.set_page_config(page_title="Tóm tắt bệnh án", page_icon=str(GOC / "logo.svg"), layout="wide", initial_sidebar_state="auto")
S = st.session_state
LOGO = f"<img src='data:image/svg+xml;base64,{base64.b64encode((GOC / 'logo.svg').read_bytes()).decode()}' alt=''>"


# ---------- Dữ liệu ----------
def ve_dau():
    S.phong = S.mo = None


CA_BENH, NHANH, BIEU_MAU, DU_PHIEU = "Tổng quan ca bệnh", "Nhìn nhanh", "Biểu mẫu tiếp nhận", "Phiếu nguồn"


S.setdefault("phong", None)  # khung đang phóng to
S.setdefault("mo", None)
S.setdefault("trang_lon", CA_BENH)
ds_ca = {loi.doc_ca(t)["ten"]: t for t in sorted((GOC / "ca").glob("*.json"))}
# Trình duyệt hoặc tiện ích dịch trang sẽ sửa thẳng chữ, làm app hỏng và có thể đổi chữ trong bệnh án.
# chay_web.py đã chặn từ đầu; ở đây chặn thêm và báo rõ nếu vẫn có thứ đang dịch (dấu hiệu: thẻ <font> lạ).
st.html("""<script>
(() => {
  const h = document.documentElement;
  h.lang = 'vi'; h.translate = false; h.classList.add('notranslate');
  if (window.__a03_dich) return;
  const xem = () => {
    if (!document.querySelector('[data-testid="stApp"] font') || document.getElementById('a03-dich')) return;
    const d = document.createElement('div');
    d.id = 'a03-dich';
    d.style.cssText = 'position:fixed;inset:auto 0 0 0;z-index:999999;padding:14px 20px;background:#f7c9cf;color:#3d1219;font:600 17px sans-serif;text-align:center';
    d.textContent = 'Trình duyệt hoặc tiện ích đang dịch trang này, chữ trong bệnh án có thể bị đổi. Hãy tắt dịch cho trang này rồi tải lại. ';
    const n = document.createElement('button');
    n.textContent = 'Tải lại';
    n.style.cssText = 'margin-left:10px;padding:6px 16px;border:0;border-radius:8px;background:#fff;color:#3d1219;font:inherit;cursor:pointer';
    n.onclick = () => location.reload();
    d.append(n); document.body.append(d);
  };
  window.__a03_dich = new MutationObserver(xem);
  window.__a03_dich.observe(document.body, {childList: true, subtree: true});
  xem();
})();
</script>""", unsafe_allow_javascript=True)
dau_trang = st.container()  # vẽ sau, khi đã đối chiếu xong
S.ca = S.get("ca", next(iter(ds_ca)))  # gán lại để không mất người đang xem khi sang trang khác
ca = loi.doc_ca(ds_ca[S.ca])
goc = ca["phieu"]
ai = loi.cau_hinh_ai()


def khoa_ca(g):
    return hashlib.md5(json.dumps([g, ai and ai[3]], ensure_ascii=False).encode()).hexdigest()[:10]


khoa = khoa_ca(goc)
if khoa not in S:  # nhớ cả lỗi, để không tự gọi lại AI sau mỗi lần bấm
    S[khoa] = {"y": None, "loi": "chưa có khóa API"}
    if ai:
        try:
            with st.spinner("AI đang đọc 8 phiếu..."):
                S[khoa] = {"y": loi.trich_ai(goc), "loi": ""}
        except loi.LoiAI as e:
            S[khoa]["loi"] = str(e)
dung_ai = S[khoa]["y"] is not None
dat, bi_loai = loi.kiem_nguon(S[khoa]["y"] if dung_ai else loi.trich_quy_tac(goc), goc)
sot = loi.chua_nhac(dat, goc)


def ma_viec(c):
    return hashlib.md5((khoa + c["loai"] + c["mo_ta"]).encode()).hexdigest()[:8]


def doi_chieu(g, k):
    """Phiếu sau khi áp các lựa chọn của người xem, cảnh báo thuốc, và những chỗ còn phải kiểm tra."""
    p, da_xem = copy.deepcopy(g), S.get(f"thuoc_{k}", {})
    for (ma_sua, muc), v in S.get(f"sua_{k}", {}).items():
        for ma, o in p.items():
            if ma_sua in (None, ma) and o.get(muc, "").strip():
                o[muc] = v
    # Cảnh báo thuốc luôn tính trên phiếu GỐC: chọn "không dị ứng" không làm nó tự biến mất.
    thuoc = [c for c in loi.canh_bao(g) if c["loai"] == THUOC]
    khac = [c for c in loi.canh_bao(p) if c["loai"] != THUOC]
    # BMI tính từ cân nặng, chiều cao: chỉ hỏi khi hai số này đã thống nhất
    if any(c["loai"] in ("Cân nặng không khớp", "Chiều cao không khớp") for c in khac):
        khac = [c for c in khac if c["loai"] != "BMI không khớp"]
    return p, thuoc, khac + [c for c in thuoc if c["mo_ta"] not in da_xem]


# (mã phiếu hoặc None nếu áp dụng mọi phiếu, tên ô) -> giá trị đúng
sua = S.setdefault(f"sua_{khoa}", {})
thuoc_da_xem = S.setdefault(f"thuoc_{khoa}", {})
de_sau = S.setdefault(f"sau_{khoa}", [])
da_xem_muc = S.setdefault(f"xem_{khoa}", {})  # mục đã tích “Đã kiểm tra” -> dấu nội dung lúc tích
phieu, cb_thuoc, con = doi_chieu(goc, khoa)
cb_khac = [c for c in con if c["loai"] != THUOC]


def thu_tu(c):
    k = ma_viec(c)
    return (de_sau.index(k) + 1 if k in de_sau else 0, c["muc_do"] != "Cao")


con.sort(key=thu_tu)


# ---------- Hàm dùng chung ----------
def phong_to(ma):
    S.phong = ma


def dat_sua(ma, muc, v):
    sua[(ma, muc)] = v


def hoan_sau(k):
    if k in de_sau:
        de_sau.remove(k)
    de_sau.append(k)


def mo_dong(i):
    S.mo = None if S.mo == i else i


def gia_tri(muc):
    """Giá trị nếu các phiếu thống nhất, None nếu lệch, '' nếu không phiếu nào ghi."""
    v = [o[muc] for o in phieu.values() if o.get(muc, "").strip()]
    if not v:
        return ""
    ham = loi.doc_di_ung if muc == "Dị ứng" else loi.chuan
    return max(v, key=len) if len({ham(x) for x in v}) == 1 else None


def hien(muc):
    v = gia_tri(muc)
    return ":red[các phiếu ghi khác nhau]" if v is None else (v or "chưa ghi")


def viet_du(cau):
    for tat, du in VIET_DU.items():
        cau = re.sub(rf"\b{tat}\b", du, cau)
    return cau[:1].upper() + cau[1:]


@st.cache_data
def bang_tu():
    """[(từ, giải nghĩa, loại)] lấy từ bảng 1 và bảng 5 của VIET_TAT.md."""
    phan = re.split(r"^## \d+\..*$", (GOC / "VIET_TAT.md").read_text(encoding="utf-8"), flags=re.M)
    kq = []
    for p, loai in ((phan[1], "Viết tắt y khoa"), (phan[5], "Thuật ngữ")):
        for d in [d for d in p.splitlines() if d.startswith("| ")][1:]:
            tu, *_, don = [o.strip() for o in d.strip("|").split("|")]
            kq += [(t.strip(), don, loai) for t in tu.split(",")]
    return kq


def nghia(cau):
    return [(t, n, loai) for t, n, loai in bang_tu() if re.search(rf"\b{re.escape(t)}\b", cau, re.I)]


def dau_thuoc(d):
    """Dấu đi kèm thuốc trùng nhóm dị ứng, luôn hiện kể cả khi đã quyết định."""
    for c in cb_thuoc:
        cau = loi.chuan(c["cau"])
        if any((n["phieu"], n["muc"]) == tuple(c["nguon"][1])
               and (loi.chuan(n["trich"]) in cau or cau in loi.chuan(n["trich"])) for n in d["nguon"]):
            return f"⚠️ trùng nhóm dị ứng ({thuoc_da_xem.get(c['mo_ta'], 'chưa xem')})"
    return ""


def to_sang(ma, muc, trich):
    """Nguyên văn một ô trong phiếu, tô sáng đoạn đã dùng."""
    nd = html.escape(goc[ma][muc])
    for t in dict.fromkeys(html.escape(t) for t in trich):
        nd = re.sub(re.escape(t), lambda m: f"<mark>{m.group()}</mark>", nd, count=1, flags=re.I)
    return nd


def cau_goc(ma, muc, trich):
    st.markdown(f"**{TEN[ma]}**, ô “{muc}”:<br>{to_sang(ma, muc, trich)}", unsafe_allow_html=True)


def nhap_so_khac(ma, muc, k):
    with st.form(f"f_{k}", border=False):
        v = st.text_input(f"{muc} đúng là")
        if st.form_submit_button("Lưu") and v.strip():
            if muc in O_SO and loi.so(v) is None:
                st.error("Ô này cần một con số.")
            else:
                dat_sua(ma, muc, v.strip())
                st.rerun()


# ---------- Khung ----------
def khung(ma):
    """Một khung màu: nhãn như một tab, nút phóng to và phần nội dung."""
    ten, _, ve = KHUNG[ma]
    with st.container(key=f"khung_{ma}", gap=None):
        with st.container(key=f"nhan_{ma}", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
            st.markdown(f"**{ten}**" + (f" ({len(con)})" if ma == "kiem" and con else ""), width="content")
            st.button("Thu nhỏ" if S.phong else "Phóng to", key=f"p_{ma}", type="tertiary", width="content",
                      on_click=phong_to, args=(None if S.phong else ma,))
        with st.container(key=f"than_{ma}", gap="xsmall"):
            ve()


# ---------- Khung "Cần kiểm tra" ----------
def viec_thuoc(c, k):
    (ma_du, _), (ma_t, _) = c["nguon"]
    st.markdown("**Thuốc có thể trùng với dị ứng**")
    st.markdown(f"Dị ứng đã ghi: **{goc[ma_du]['Dị ứng']}** :gray[({TEN[ma_du]})]\n\n"
                f"Thuốc đang ghi: **{c['cau']}** :gray[({TEN[ma_t]})]\n\n"
                "Hai tên này cùng một nhóm thuốc. Công cụ chỉ nhắc, bác sĩ hoặc dược sĩ quyết định.")
    if st.button("Cần bác sĩ xem lại thuốc", key=f"d_{k}", type="primary", width="stretch"):
        thuoc_da_xem[c["mo_ta"]] = "Cần bác sĩ xem lại thuốc"
        st.rerun()
    with st.expander("Bác sĩ đã xem và vẫn giữ thuốc"):
        with st.form(f"f_{k}", border=False):
            ly_do = st.text_input("Lý do giữ")
            if st.form_submit_button("Lưu") and ly_do.strip():
                thuoc_da_xem[c["mo_ta"]] = f"Giữ thuốc, lý do: {ly_do.strip()}"
                st.rerun()


def viec_bmi(c, k):
    ma, muc = c["nguon"][0]
    o, dung = phieu[ma], "Không" if loi.chuan(phieu[ma][muc]) == "có" else "Có"
    st.markdown("**Ô BMI không khớp với cân nặng, chiều cao**")
    st.markdown(f"{TEN[ma]} ghi **{o['Cân nặng (kg)']} kg**, **{o['Chiều cao (cm)']} cm**, "
                f"tính ra BMI **{c['mo_ta'].split()[-1].replace('.', ',')}**. "
                f"Nhưng ô “{muc}” đang chọn **{o[muc]}**.")
    st.button(f"Sửa thành “{dung}”", key=f"s_{k}", type="primary", on_click=dat_sua, args=(ma, muc, dung), width="stretch")


def viec_go_nham(c, k):
    ma, muc = c["nguon"][0]
    st.markdown(f"**{muc} ghi “{phieu[ma][muc]}”, có thể gõ nhầm**")
    khac = [f"{phieu[m][muc]} ({TEN[m]})" for m in phieu if m != ma and phieu[m].get(muc, "").strip()]
    st.markdown(f"Số này ở **{TEN[ma]}**, nằm ngoài khoảng có thể xảy ra." +
                (f" Các lần đo khác: {', '.join(khac)}." if khac else ""))
    nhap_so_khac(ma, muc, k)


def viec_lech(c, k):
    muc = c["nguon"][0][1]
    st.markdown(f"**{muc}: các phiếu ghi khác nhau**")
    st.markdown("Bấm vào thông tin đúng:")
    # gộp các phiếu ghi cùng một ý, giữ cách ghi đầy đủ nhất
    gom = {}
    for ma, _ in c["nguon"]:
        v = phieu[ma][muc]
        gom.setdefault(loi.doc_di_ung(v) if muc == "Dị ứng" else loi.chuan(v), []).append((v, TEN[ma]))
    for j, nhom in enumerate(gom.values()):
        v = max((v for v, _ in nhom), key=len)
        o_dau = nhom[0][1] if len(nhom) == 1 else f"{len(nhom)} phiếu"
        st.button(f"**{v}** · {o_dau}", key=f"c_{k}_{j}", on_click=dat_sua, args=(None, muc, v), width="stretch",
                  help="Ghi ở: " + ", ".join(t for _, t in nhom))
    if muc == "Dị ứng":
        st.caption("“Chưa ghi nhận” không có nghĩa là chắc chắn không dị ứng.")
    with st.expander("Nhập thông tin khác"):
        nhap_so_khac(None, muc, k)


def ve_kiem():
    if con:
        c, k = con[0], ma_viec(con[0])
        if c["loai"] == THUOC:
            viec_thuoc(c, k)
        elif c["loai"] == "BMI không khớp":
            viec_bmi(c, k)
        elif c["loai"].endswith("bất thường"):
            viec_go_nham(c, k)
        else:
            viec_lech(c, k)
        if len(con) > 1:
            st.button(f"Để sau, xem chỗ khác ({len(con) - 1})", key=f"sau_{k}", type="tertiary", on_click=hoan_sau, args=(k,))
    else:
        st.markdown("✓ Không còn chỗ nào cần kiểm tra theo các quy tắc hiện có.")
    if sua or thuoc_da_xem:
        st.markdown("**Đã quyết định**")
        for kho in (sua, thuoc_da_xem):
            for n, (key, v) in enumerate(list(kho.items())):
                with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
                    st.markdown(f"{key[1]}: **{v}**" if kho is sua else
                                f"{next(c['cau'] for c in cb_thuoc if c['mo_ta'] == key)} **{v}**", width="stretch")
                    st.button("Chọn lại", key=f"l_{kho is sua}_{n}", type="tertiary", on_click=kho.pop, args=(key,), width="content")


# ---------- Các khung còn lại ----------
def ve_chi_so():
    cot = [ma for ma in LUC_DO if any(phieu[ma].get(m, "").strip() for m in SINH_HIEU)]
    if not cot:
        st.markdown(":gray[Các phiếu không ghi chỉ số nào.]")
        return
    dong = ["| | " + " | ".join(LUC_DO[ma] for ma in cot) + " |", "|---|" + "---|" * len(cot)]
    for muc, ten in SINH_HIEU.items():
        o = [phieu[ma].get(muc, "").strip() for ma in cot]
        nghi = [c["nguon"][0][0] for c in cb_khac if c["loai"] == f"{muc} bất thường"]
        if any(o):
            dong.append(f"| {ten} | " + " | ".join(
                (f":red[**{v}** gõ nhầm?]" if ma in nghi else f"**{v}**") if v else "–" for ma, v in zip(cot, o)) + " |")
    st.markdown("\n".join(dong))


def thuoc_trung():
    """Thuốc dùng trước khi vào viện mà cũng có ở khung điều trị: {số dòng: (phần giữ lại, phần chuyển sang điều trị)}."""
    tai_vien = set().union(*(loi.ten_rieng(d["noi_dung"]) for d in dat if d["nhom"] == "Điều trị"),
                           *(loi.ten_rieng(s["cau"]) for s in sot if loi.TU_DO[s["muc"]] == "Điều trị"))
    kq = {}
    for i, d in enumerate(dat):
        ten = loi.ten_rieng(d["noi_dung"])
        if d["nhom"] != "Thuốc đang dùng" or not ten & tai_vien:
            continue
        if ten <= tai_vien:
            kq[i] = ("", d["noi_dung"])
        else:  # dòng có nhiều thuốc: chỉ chuyển thuốc bị trùng
            doan = [x.rstrip(".") for x in re.split(r"[,;.]\s+", d["noi_dung"]) if x]
            kq[i] = tuple(", ".join(x for x in doan if bool(loi.ten_rieng(x) & tai_vien) == chuyen) for chuyen in (False, True))
    return kq


def dong_nhom(*nhom):
    """[(số dòng, dữ kiện, chữ hiện ra)] của các nhóm, đã bỏ dòng lặp và chuyển thuốc trùng sang điều trị."""
    kq = []
    da_hien = set()  # hai phiếu ghi y hệt nhau thì chỉ hiện một lần
    trung = thuoc_trung()
    for i, d in enumerate(dat):
        chu_dong = d["noi_dung"]
        if d["nhom"] == "Dị ứng" and "dị ứng" not in loi.chuan(chu_dong):
            chu_dong = "Dị ứng: " + chu_dong  # phiếu chỉ ghi “Không” thì đứng riêng sẽ khó hiểu
        if i in trung:
            if "Điều trị" in nhom:
                chu_dong = "Trước vào viện: " + trung[i][1]
            elif d["nhom"] in nhom:
                chu_dong = trung[i][0]
        ma_y = (d["nhom"], loi.chuan(chu_dong))
        if not (d["nhom"] in nhom or i in trung and "Điều trị" in nhom) or not chu_dong or ma_y in da_hien:
            continue
        da_hien.add(ma_y)
        kq.append((i, d, chu_dong))
    return kq


def ve_nhom(*nhom):
    """Các ý tóm tắt của một khung; câu AI bỏ sót cũng hiện ngay trong khung đó."""
    da_hien = dong_nhom(*nhom)
    for i, d, chu_dong in da_hien:
        dau = dau_thuoc(d)
        st.button(("▸ " if S.mo == i else "• ") + viet_du(chu_dong) + (f" :red[{dau}]" if dau else ""),
                  key=f"y_{khoa}_{nhom[0]}_{i}", type="tertiary", on_click=mo_dong, args=(i,))
    thieu = [s for s in sot if loi.TU_DO[s["muc"]] in nhom]
    nang, nhe = [s for s in thieu if s["quan_trong"]], [s for s in thieu if not s["quan_trong"]]
    if nang:
        st.markdown("**⚠️ Tóm tắt còn thiếu, chép từ phiếu:**\n" +
                    "\n".join(f"- {s['cau']} :gray[({TEN[s['phieu']]})]" for s in nang))
    if nhe:
        with st.expander(f"{len(nhe)} câu khác chưa có đủ trong tóm tắt"):
            st.markdown("\n".join(f"- {s['cau']} :gray[({TEN[s['phieu']]})]" for s in nhe))
    if not da_hien and not thieu:
        st.markdown(":gray[Các phiếu không ghi gì ở mục này.]")


def ve_goc():
    if S.mo is None or S.mo >= len(dat):
        st.markdown(":gray[Bấm vào một dòng có dấu • ở các khung khác, câu gốc và nghĩa của chữ viết tắt sẽ hiện ở đây.]")
        return
    d = dat[S.mo]
    for ma, muc in dict.fromkeys((n["phieu"], n["muc"]) for n in d["nguon"]):
        cau_goc(ma, muc, [n["trich"] for n in d["nguon"] if (n["phieu"], n["muc"]) == (ma, muc)])
    for loai, tu in groupby(nghia(d["noi_dung"]), key=lambda x: x[2]):
        st.markdown(f"**{loai}**\n" + "\n".join(f"- **{t}**: {n}" for t, n, _ in tu))


# mã: (nhãn, màu nhãn, hàm vẽ). Khung cao theo nội dung để không che mất thông tin nào.
KHUNG = {
    "kiem": ("Cần kiểm tra", "#f7c9cf", ve_kiem),
    "goc": ("Câu gốc và viết tắt y khoa", "#d9dce3", ve_goc),
    "chi_so": ("Chỉ số qua các lần đo", "#bfdcf5", ve_chi_so),
    "vao_vien": ("Lý do vào viện", "#fbe7a8", lambda: ve_nhom("Lý do vào viện", "Bệnh sử")),
    "tien_su": ("Bệnh sẵn có, thuốc đang dùng", "#d8cbf2", lambda: ve_nhom("Tiền sử", "Thuốc đang dùng", "Dị ứng")),
    "kham": ("Khám và xét nghiệm", "#bfe6cf", lambda: ve_nhom("Khám và diễn biến", "Cận lâm sàng")),
    "dieu_tri": ("Điều trị và chăm sóc", "#fbd3b4", lambda: ve_nhom("Điều trị", "Chăm sóc"))}
# mỗi cột một nhóm ý nghĩa, quan trọng nhất ở bên trái
COT = [["chi_so", "kham"], ["tien_su", "dieu_tri"], ["vao_vien", "kiem", "goc"]]


# ---------- Tab "8 phiếu gốc" ----------
def to_mau(ma, muc):
    """Nguyên văn một ô: tô xanh chỗ đã vào tóm tắt (rê chuột để xem dòng tóm tắt), tô cam câu còn thiếu."""
    nd = goc[ma][muc]
    dau = [None] * len(nd)
    doan = [(n["trich"], d["noi_dung"]) for d in dat for n in d["nguon"] if (n["phieu"], n["muc"]) == (ma, muc)]
    doan += [(s["cau"], "") for s in sot if (s["phieu"], s["muc"]) == (ma, muc)]  # tô sau nên đè lên màu xanh
    for trich, dong in doan:
        i = nd.lower().find(trich.strip().lower())
        if i >= 0:
            dau[i:i + len(trich.strip())] = [dong] * len(trich.strip())
    kq = ""
    for dong, nhom in groupby(zip(dau, nd), key=lambda x: x[0]):
        chu_goc = html.escape("".join(c for _, c in nhom))
        kq += chu_goc if dong is None else (
            f"<mark class='da' title='Tóm tắt: {html.escape(dong, quote=True)}'>{chu_goc}</mark>" if dong else
            f"<mark class='thieu' title='Chưa có đủ trong tóm tắt'>{chu_goc}</mark>")
    return kq


def ve_phieu(ma):
    lech = {muc for c in loi.canh_bao(goc) for m, muc in c["nguon"] if m == ma}
    dong = ""
    for muc, v in goc[ma].items():
        nd = "<i class='trong'>(bỏ trống)</i>" if not v.strip() else to_mau(ma, muc) if muc in loi.TU_DO else html.escape(v)
        dong += (f"<tr><td class='o'>{html.escape(muc)}</td><td>{nd}"
                 + (" <span class='lech'>cần kiểm tra</span>" if muc in lech else "") + "</td></tr>")
    with st.container(key=f"phieu_{ma}", gap=None):
        with st.container(key=f"nhan_phieu_{ma}"):
            st.markdown(f"**{TEN[ma]}** ({ma})", help=loi.TEN_PHIEU[ma])
        with st.container(key=f"than_phieu_{ma}"):
            st.markdown(f"<table class='phieu'>{dong}</table>", unsafe_allow_html=True)


def trang_phieu():
    st.markdown(f"Toàn bộ thông tin trên {len(goc)} phiếu lúc tiếp nhận, giữ nguyên văn.")
    st.markdown("<table class='chu_thich'>"
                "<tr><td><mark class='da'>Màu xanh</mark></td><td>Đã có trong tóm tắt, rê chuột để xem dòng tóm tắt</td></tr>"
                "<tr><td><mark class='thieu'>Màu cam</mark></td><td>Chưa có đủ trong tóm tắt</td></tr>"
                "<tr><td><span class='lech'>cần kiểm tra</span></td><td>Các phiếu ghi lệch nhau, số bất thường hoặc thuốc trùng dị ứng</td></tr>"
                "</table>", unsafe_allow_html=True)
    chon = st.pills("Chỉ xem phiếu", list(goc), format_func=TEN.get, selection_mode="multi", key=f"loc_{khoa}")
    ds = [ma for ma in goc if not chon or ma in chon]
    # xếp phiếu vào cột đang ngắn hơn để hai cột dài gần bằng nhau
    cot, dai = st.columns(2), [0, 0]
    for ma in ds:
        i = dai.index(min(dai))
        dai[i] += sum(1 + len(v) // 55 for v in goc[ma].values()) + 3
        with cot[i]:
            ve_phieu(ma)


def giai_thich():
    so_o = sum(bool(o.get(m, "").strip()) for o in goc.values() for m in loi.TU_DO)
    nguoi = "AI đọc" if dung_ai else "Chưa có AI, nên công cụ chép nguyên câu từ"
    st.markdown(f"""**Tóm tắt cái gì?** {len(goc)} phiếu giấy tờ của một người bệnh lúc mới vào viện.

1. {nguoi} **{so_o} ô mô tả bệnh** trong {len(goc)} phiếu: lý do vào viện, bệnh sử, dị ứng, tiền sử, khám, xét nghiệm, điều trị, chăm sóc.
{'2. AI **gộp các ý trùng nhau** thành **' + str(len(dat)) + ' dòng ngắn** và ghi rõ mỗi dòng lấy từ câu nào.' if dung_ai else '2. Mỗi câu là một dòng, chưa gộp ý trùng.'}
3. Code kiểm tra lại câu trích, con số, tên thuốc và chữ “không, chưa”. Dòng nào sai thì bỏ (ca này bỏ {len(bi_loai)} dòng).
4. Code tìm câu trong phiếu chưa có đủ trong tóm tắt (ca này còn {len(sot)} câu) và hiện ra để bạn đọc.

Tên, tuổi, phòng, chỉ số và các chỗ ghi lệch do **code** lấy thẳng từ phiếu, không qua AI.

Muốn đối chiếu, mở mục **{DU_PHIEU}**.""")


def ban_tai():
    dong = [f"# {ca['ten']}", "", "CA MÔ PHỎNG. Bản nháp do công cụ tổng hợp, cần người đọc kiểm tra lại.", ""]
    for nhom in loi.NHOM:
        y = [d for d in dat if d["nhom"] == nhom]
        if y:
            dong += [f"## {nhom}"] + [f"- {d['noi_dung']} [{'; '.join(TEN[n['phieu']] + ', ' + n['muc'] for n in d['nguon'])}] "
                                      f"{dau_thuoc(d)}".rstrip() for d in y] + [""]
    if sua or thuoc_da_xem:
        dong += ["## Người xem đã quyết định"] + [f"- {muc}: {v}" for (_, muc), v in sua.items()]
        dong += [f"- {c['cau']} {thuoc_da_xem[c['mo_ta']]}" for c in cb_thuoc if c["mo_ta"] in thuoc_da_xem] + [""]
    if sot:
        dong += ["## Câu chưa có đủ trong tóm tắt"] + [f"- {s['cau']} [{TEN[s['phieu']]}, {s['muc']}]" for s in sot]
    return "\n".join(dong)


# ---------- Trang "Tổng quan ca bệnh" ----------
TRUONG = [("Tiếp nhận", "Lý do vào viện"), ("Tiếp nhận", "Bệnh sử"), ("Tiền sử", "Tiền sử"), ("An toàn", "Dị ứng"), ("Thuốc", "Thuốc đang dùng"),
          ("Khám", "Sinh hiệu"), ("Khám", "Khám và diễn biến"), ("Khám", "Cận lâm sàng"), ("Điều trị", "Điều trị"), ("Điều trị", "Chăm sóc")]


def muc_code(nhom, ten, muc):
    """Một mục lấy thẳng từ phiếu bằng code. Các phiếu ghi lệch thì hiện hết các cách ghi."""
    o = [(ma, muc) for ma in phieu if phieu[ma].get(muc, "").strip()]
    v = gia_tri(muc)
    dong = [v] if v else [f"{phieu[ma][muc]} ({TEN[ma]})" for ma, _ in o]
    return {"nhom": nhom, "ten": ten, "dong": dong, "lech": v is None, "nguon": [(ma, m, []) for ma, m in o], "thieu": []}


def cac_muc():
    """Các mục của bản tóm tắt: [{nhom, ten, dong, lech, nguon: [(phiếu, ô, [đoạn trích])], thieu}]."""
    kq = [muc_code("Hành chính", t, t) for t in ("Họ và tên", "Tuổi", "Giới tính", "Chẩn đoán")]
    for nhom, ten in TRUONG:
        if ten == "Sinh hiệu":
            ma = next((m for m in reversed(LUC_DO) if any(phieu[m].get(x, "").strip() for x in SINH_HIEU)), None)
            o = [x for x in SINH_HIEU if ma and phieu[ma].get(x, "").strip()]
            nghi = {c["nguon"][0][1] for c in cb_khac if c["loai"].endswith("bất thường") and c["nguon"][0][0] == ma}
            m = {"nhom": nhom, "ten": ten, "lech": bool(nghi), "thieu": [], "nguon": [(ma, x, []) for x in o],
                 "dong": [" · ".join(f"{SINH_HIEU[x]}: {phieu[ma][x]}" + (" ⚠ gõ nhầm?" if x in nghi else "") for x in o)] if o else []}
        else:
            m = muc_code(nhom, ten, "Dị ứng") if ten == "Dị ứng" else {"nhom": nhom, "ten": ten, "dong": [], "lech": False, "nguon": [], "thieu": []}
            for _, d, chu_dong in dong_nhom(ten):
                if ten == "Dị ứng" and any(n["muc"] == "Dị ứng" for n in d["nguon"]):
                    continue  # ô này code đã lấy thẳng từ phiếu, theo cả lựa chọn của người xem
                dau = dau_thuoc(d)
                m["dong"].append(viet_du(chu_dong) + (f" {dau}" if dau else ""))
                m["lech"] |= bool(dau)
                for n in d["nguon"]:
                    cu = next((x for x in m["nguon"] if x[:2] == (n["phieu"], n["muc"])), None)
                    if cu:
                        cu[2].append(n["trich"])
                    else:
                        m["nguon"].append((n["phieu"], n["muc"], [n["trich"]]))
            m["thieu"] = [s for s in sot if loi.TU_DO[s["muc"]] == ten]
        if m["dong"] or m["thieu"]:
            kq.append(m)
    return kq


def dau_muc(m):
    return hashlib.md5(json.dumps([m["dong"], [s["cau"] for s in m["thieu"]]], ensure_ascii=False).encode()).hexdigest()


def tich(ten, dau, k):
    if S[k]:
        da_xem_muc[ten] = dau
    else:
        da_xem_muc.pop(ten, None)


def da_xem(m):  # nội dung đổi sau khi tích thì phải xem lại
    return da_xem_muc.get(m["ten"]) == dau_muc(m)


def ve_muc(i, m):
    with st.container(key=f"muc_{i}"):
        a, b = st.columns([1, 3.4])
        with a:
            st.markdown(f"**{m['ten']}**")
            k = f"tich_{khoa}_{i}_{dau_muc(m)[:6]}"
            st.session_state[k] = da_xem(m)
            st.checkbox("Đã kiểm tra", key=k, on_change=tich, args=(m["ten"], dau_muc(m), k))
        e = html.escape
        nd = "".join(f"<div class='dong{' do' if m['lech'] and ('⚠' in d or m['nhom'] != 'Điều trị') else ''}'>{e(d)}</div>" for d in m["dong"])
        if m["lech"] and len(m["dong"]) > 1 and m["nguon"][0][1] in ("Dị ứng", "Tuổi", "Chẩn đoán", "Họ và tên", "Giới tính"):
            nd = "<div class='dong do'><b>Các phiếu ghi khác nhau:</b></div>" + nd
        if m["nguon"]:
            ghi = f"{TEN[m['nguon'][0][0]]} · {m['nguon'][0][1]}" if len(m["nguon"]) == 1 else ten_nguon(m)
            nd += f"<details><summary>↳ Xem nguồn: {e(ghi)}</summary>" + "".join(
                f"<div class='nguon'><b>{e(TEN[ma])} → {e(o)}</b><br>{to_sang(ma, o, t)}</div>" for ma, o, t in m["nguon"]) + "</details>"
        if m["thieu"]:
            nang = [s for s in m["thieu"] if s["quan_trong"]]
            chi_tiet = "".join(f"<div class='nguon thieu_'><b>{e(TEN[s['phieu']])}</b><br>{e(s['cau'])}</div>" for s in m["thieu"])
            nd += f"<details{' open' if nang else ''}><summary class='cam'>{len(m['thieu'])} câu trong phiếu chưa có đủ trong tóm tắt</summary>{chi_tiet}</details>"
        b.markdown(f"<div class='noi_dung'>{nd}</div>", unsafe_allow_html=True)


def the_so(nhan, so_, phu, mau="transparent"):
    return f"<div class='the_so' style='border-top-color:{mau}'><small>{nhan}</small><b>{so_}</b><span>{phu}</span></div>"


def ten_nguon(m):
    ds = list(dict.fromkeys(TEN[ma] for ma, _, _ in m["nguon"]))
    return ", ".join(ds) if len(ds) < 4 else f"{ds[0]} và {len(ds) - 1} phiếu khác"


def bang_nhap(ds):
    e = html.escape
    dong = "".join(f"<tr><td>{e(m['nhom'])}</td><td>{e(m['ten'])}</td><td>{'<br>'.join(e(d) for d in m['dong']) or '<i>Chưa có trong tóm tắt</i>'}</td>"
                   f"<td>{e(ten_nguon(m))}</td></tr>" for m in ds)
    st.markdown("<div class='cuon'><table class='nhap'><thead><tr><th>Nhóm biểu mẫu</th><th>Trường</th><th>Bản nháp</th><th>Nguồn</th></tr></thead>"
                f"<tbody>{dong}</tbody></table></div>", unsafe_allow_html=True)
    st.markdown(":gray[Bản nháp chỉ hỗ trợ nhập liệu. Nhân viên cần đối chiếu và xác nhận trước khi lưu vào hồ sơ.]")
    ra = {"ca": ca["ten"], "ca_mo_phong": True, "can_nguoi_kiem_tra": True, "muc_da_kiem_tra": [m["ten"] for m in ds if da_xem(m)],
          "du_lieu": {m["ten"]: {"noi_dung": m["dong"], "nguon": [{"phieu": ma, "o": o} for ma, o, _ in m["nguon"]],
                                 "cau_chua_co_du": [s["cau"] for s in m["thieu"]]} for m in ds}}
    vi_sao = f"Còn {len(con)} chỗ cần kiểm tra trước khi tải." if con else None
    with st.container(horizontal=True):
        st.download_button("Tải bản nháp JSON", json.dumps(ra, ensure_ascii=False, indent=2), "ban_nhap.json", "application/json",
                           type="primary", disabled=bool(con), help=vi_sao, width="content")
        st.download_button("Tải bản đọc", ban_tai(), "tom_tat.md", disabled=bool(con), help=vi_sao, width="content")


def trang_ca():
    ds = cac_muc()
    xong = sum(da_xem(m) for m in ds)
    co_dl = [ma for ma in goc if any(v.strip() for v in goc[ma].values())]
    duyet_xong = xong == len(ds) and not con
    for c, t in zip(st.columns(4), [
            the_so("Biểu mẫu trong quy trình", len(goc), "phiếu tiếp nhận"),
            the_so("Mục có dữ liệu nguồn", len(ds), "đã gom từ các phiếu"),
            the_so("Cần xác minh", len(con), "chỗ lệch hoặc bất thường" if con else "không còn chỗ nào", "#d98a7f" if con else "#7fc4a0"),
            the_so("Trạng thái", "Đã xem hết" if duyet_xong else "Đang duyệt", f"đã kiểm tra {xong}/{len(ds)} mục")]):
        c.markdown(t, unsafe_allow_html=True)
    a, b = st.columns([1.5, 1])
    with a, st.container(key="tam_tom_tat"):
        st.markdown("#### Tóm tắt tiếp nhận")
        for i, m in enumerate(ds):
            ve_muc(i, m)
    with b:
        with st.container(key="tam_chu_y"):
            st.markdown("#### Cần chú ý" + (f" ({len(con)})" if con else ""))
            with st.container(key="hop_canh" if con else "hop_on"):
                ve_kiem()
        with st.container(key="tam_tien_do"):
            st.markdown("#### Tiến độ biểu mẫu")
            dong = ""
            for i, ma in enumerate(goc, 1):
                ghi = sum(bool(v.strip()) for v in goc[ma].values())
                dong += f"<li>{i:02d}&nbsp; {html.escape(TEN[ma])}<span>{f'{ghi}/{len(goc[ma])} ô đã ghi' if ghi else 'Chưa có dữ liệu'}</span></li>"
            st.markdown(f"<ul class='tien_do'>{dong}</ul><div class='thanh_td'><i style='width:{100 * len(co_dl) // len(goc)}%'></i></div>"
                        f"<div class='nho'>{len(co_dl)}/{len(goc)} biểu mẫu có dữ liệu</div>", unsafe_allow_html=True)
    with st.container(key="tam_nhap"):
        nhap, nguon = st.tabs(["Bản nháp biểu mẫu", "Phiếu nguồn"])
        with nhap:
            bang_nhap(ds)
        with nguon:
            st.markdown("".join(f"<div class='hang_nguon'><b>{html.escape(TEN[ma])} → {html.escape(o)}</b><br>{html.escape(goc[ma][o])}"
                                f"<small>Dùng cho mục: {html.escape(m['ten'])}</small></div>" for m in ds for ma, o, _ in m["nguon"]), unsafe_allow_html=True)


# ---------- Màu ----------
# light-dark(): trình duyệt tự chọn màu theo nền trắng hoặc đen đang dùng, đổi nền là đổi ngay
nen, the, chu = "light-dark(#f4f7fb, #0f1620)", "light-dark(#ffffff, #18212d)", "light-dark(#172b43, #e8eef4)"
css = f""".stApp {{background:{nen}; color:{chu}}}
.stApp header {{background:transparent; height:3.2rem; min-height:0}} .stApp header, .stApp header * {{pointer-events:none}}
.stApp header button, .stApp header button * {{pointer-events:auto}}
.stAppDeployButton {{display:none}} .st-key-thanh {{padding-right:2.6rem}}
.st-key-nguoi_benh p {{font-size:clamp(.95rem, 1.1vw, 1.4rem) !important}} .st-key-nguoi_benh {{padding-top:.25rem}}
.hieu {{display:flex; align-items:center; gap:.6rem; white-space:nowrap; padding-right:.6rem}} .hieu img {{width:44px; height:44px}}
.hieu b {{display:block; font-size:1.25rem; line-height:1.2}} .hieu span {{font-size:.82rem; opacity:.7}}
[data-testid="stCaptionContainer"] p {{font-size:.78rem !important}}
.block-container {{color:{chu}; padding:.6rem 1.2rem .4rem; max-width:2400px}}
.stMarkdown p, .stMarkdown li, .stMarkdown td, .stMarkdown th {{font-size:.95rem; line-height:1.4}}
.stMarkdown table {{width:100%}} .stMarkdown td, .stMarkdown th {{padding:.22rem .4rem !important}} .stMarkdown th {{white-space:nowrap}}
h3 {{padding:0 !important}}
button p {{white-space:normal !important; overflow:visible !important}}
button[kind="tertiary"] {{min-height:0; height:auto; padding:0; justify-content:flex-start; text-align:left}}
button[kind="tertiary"] > div {{justify-content:flex-start; text-align:left}}
button[kind^="primary"] {{background:#176b87 !important; border-color:#176b87 !important; color:#fff !important}}
button[kind^="primary"]:disabled {{opacity:.5}}
button[role="radio"][aria-checked="true"], button[data-variant="pills"][data-selected="true"] {{background:#bcd5f3 !important; border-color:#bcd5f3 !important}}
button[role="radio"][aria-checked="true"] *, button[data-variant="pills"][data-selected="true"] * {{color:#1c3452 !important}}
mark {{background:rgba(255,205,80,.42); color:inherit; padding:0 .15em; border-radius:3px}}
.block-container > [data-testid="stVerticalBlock"] {{gap:.45rem}}
[class*="st-key-khung_"] {{border-radius:12px; overflow:hidden; background:{the}}}
[class*="st-key-nhan_"] {{padding:.2rem .7rem; flex-shrink:0}}
[class*="st-key-nhan_"] * {{color:#23262d !important}}
[class*="st-key-than_"] {{padding:.4rem .7rem .5rem; gap:.3rem}}
"""
da, thieu_ = "light-dark(#d3f0df, #234c39)", "light-dark(#fde0c5, #5a3a1c)"
css += f""".da {{background:{da}}} .thieu {{background:{thieu_}}} .trong {{opacity:.5}}
.lech {{background:#f7c9cf; color:#5b1f29; border-radius:8px; padding:0 .45em; font-size:.8rem; white-space:nowrap}}
.stMarkdown table.chu_thich {{width:auto}} table.chu_thich td {{border:none !important}}
table.phieu td {{vertical-align:top}} table.phieu td.o {{width:32%; opacity:.72}}
[class*="st-key-phieu_"] {{border-radius:12px; overflow:hidden; background:{the}}}
"""
for ma, (_, mau, *_) in zip(goc, [*KHUNG.values(), (0, "#c3e6e8")]):
    css += f".st-key-phieu_{ma} {{border:1.5px solid {mau}}} .st-key-nhan_phieu_{ma} {{background:{mau}}}\n"
for ma, (_, mau, _) in KHUNG.items():
    css += f".st-key-khung_{ma} {{border:1.5px solid {mau}}} .st-key-nhan_{ma} {{background:{mau}}}\n"
css += f"""[data-testid="stSidebar"] {{background:{the}; border-right:1px solid light-dark(#e4eaf0, #2a3644)}}
[data-testid="stSidebar"] button[kind="tertiary"] {{padding:.35rem .75rem}} [data-testid="stSidebar"] button > div {{justify-content:flex-start}}
[data-testid="stSidebar"] button {{justify-content:flex-start}} [data-testid="stSidebar"] .hieu {{padding-bottom:.6rem}}
[data-testid="stSidebarContent"], [data-testid="stSidebarUserContent"] {{padding-left:.6rem !important; padding-right:.6rem !important}}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{padding-left:0 !important; padding-right:0 !important}}
[data-testid="stSidebar"] button p {{white-space:nowrap}}
.st-key-trang_chinh [data-testid="stMarkdownContainer"] {{margin-bottom:0 !important}}
.st-key-trang_chinh [data-testid="stMarkdownContainer"] p {{margin-bottom:0 !important}}
@media (max-width:999px) {{[class*="st-key-dau_"] {{display:none}} [class*="st-key-dong_"] [data-testid="stHorizontalBlock"] {{gap:.3rem}} .hieu {{padding-left:2.2rem}} }}
.the_so {{border-radius:12px; padding:.75rem 1rem; background:{the}; border:1px solid light-dark(#e4eaf0, #2a3644); border-top:4px solid transparent}}
.the_so b {{display:block; font-size:1.6rem; line-height:1.35}} .the_so small, .the_so span, .nho {{display:block; opacity:.72; font-size:.82rem}}
[class*="st-key-tam_"] {{background:{the}; border:1px solid light-dark(#e4eaf0, #2a3644); border-radius:12px; padding:1rem 1.1rem; gap:.6rem}}
[class*="st-key-tam_"] h4 {{padding:0; font-size:1.1rem}}
[class*="st-key-muc_"] {{border:1px solid light-dark(#e4eaf0, #2a3644); border-radius:12px; padding:.65rem .85rem}}
[class*="st-key-muc_"] [data-testid="stVerticalBlock"] {{gap:.2rem}} [data-testid="stCheckbox"] p {{font-size:.82rem !important; opacity:.8}}
.noi_dung .dong {{margin-bottom:.15rem; line-height:1.45}} .noi_dung .do {{color:light-dark(#b54737, #f0a094)}}
.noi_dung details {{border:0 !important; margin-top:.2rem}} .noi_dung summary {{cursor:pointer; color:light-dark(#176b87, #76d0d0); font-size:.84rem; list-style:none; padding:.1rem 0}}
.noi_dung summary.cam {{color:light-dark(#96590c, #f0bd7a)}} .noi_dung summary:hover {{text-decoration:underline}}
.nguon {{background:light-dark(#f3f8fb, #1f2c3a); border-left:3px solid #56a4af; border-radius:4px; padding:.5rem .7rem; margin-top:.4rem; font-size:.88rem}}
.nguon.thieu_ {{background:light-dark(#fff8e9, #33291a); border-left-color:#d9a24a}}
.st-key-hop_canh {{background:light-dark(#fff8e9, #2c2618); border:1px solid light-dark(#f1d7a7, #5c4a24); border-radius:10px; padding:.8rem .9rem}}
.st-key-hop_on {{background:light-dark(#effaf3, #17291f); border:1px solid light-dark(#bce1cc, #2f5a42); border-radius:10px; padding:.8rem .9rem}}
ul.tien_do {{list-style:none; padding:0 !important; margin:0 !important}} ul.tien_do li {{margin:0 !important; padding:.5rem 0 !important; border-bottom:1px solid light-dark(#edf0f4, #2a3644)}}
ul.tien_do span {{float:right; font-size:.78rem; opacity:.72; padding-top:.15rem}}
.thanh_td {{height:7px; background:light-dark(#e8edf2, #2a3644); border-radius:99px; margin:.8rem 0 .3rem; overflow:hidden}} .thanh_td i {{display:block; height:100%; background:#398e8d}}
.cuon {{overflow:auto}} table.nhap td, table.nhap th {{border:0 !important; border-bottom:1px solid light-dark(#edf0f4, #2a3644) !important; padding:.55rem .6rem !important; vertical-align:top; text-align:left}}
table.nhap th {{font-size:.8rem !important; opacity:.72}} .hang_nguon {{padding:.6rem 0; border-bottom:1px solid light-dark(#edf0f4, #2a3644)}} .hang_nguon small {{display:block; opacity:.7}}
.dau_ca h1 {{font-size:1.6rem; padding:0; margin:0}} .dau_ca > div {{opacity:.72; margin-top:.15rem}}
.the_ma {{background:light-dark(#e7f2fa, #21384a); color:light-dark(#23597c, #a9d4ee); border-radius:99px; padding:.15rem .6rem; font-size:.8rem}}
button[kind="tertiary"]:hover {{color:light-dark(#176b87, #76d0d0) !important}}
[data-testid="stSidebar"] {{background:#102f4b !important; border:0 !important}} [data-testid="stSidebar"] * {{color:#d3e1ec}}
[data-testid="stSidebar"] button[kind="primary"] {{background:#245271 !important; border-color:#245271 !important}} [data-testid="stSidebar"] button[kind="primary"] * {{color:#fff; font-weight:600}}
[data-testid="stSidebar"] button[kind="tertiary"]:hover {{background:#1b4060}} [data-testid="stSidebar"] button[kind="tertiary"]:hover * {{color:#fff}}
.hop_khoa {{border:1px solid #34526b; border-radius:12px; padding:.6rem .7rem; margin-bottom:.3rem}} .hop_khoa small, .muc_menu {{display:block; color:#a9c3d4 !important; font-size:.78rem}} .muc_menu {{padding:.5rem .75rem 0}}
[class*="st-key-bang_"] {{border:1px solid light-dark(#e4eaf0, #2a3644); border-radius:12px; background:{the}; overflow:hidden}}
[class*="st-key-dau_"] {{background:light-dark(#eaf1fa, #263242)}} [class*="st-key-dau_"], [class*="st-key-dong_"] {{padding:.3rem .9rem}}
[class*="st-key-dong_"] {{border-top:1px solid light-dark(#edf0f4, #2a3644)}}
@media (min-width:1000px) {{
  [data-testid="stSidebar"] {{width:226px !important; min-width:226px !important; max-width:226px !important; transform:none !important}}
  [data-testid="stSidebarHeader"] {{display:none}} [data-testid="stSidebarUserContent"] {{padding:1rem .6rem}}
}}
"""
if S.trang_lon == NHANH:  # màn hình nhiều khung thì menu thu còn biểu tượng, nhường chỗ cho các khung
    css += """@media (min-width:1000px) {
  [data-testid="stSidebar"] {width:60px !important; min-width:60px !important; max-width:60px !important}
  [data-testid="stSidebarUserContent"] {padding:1rem .4rem} [data-testid="stSidebar"] :is(.hieu, .hop_khoa, .muc_menu) {display:none}
  [data-testid="stSidebar"] button [data-testid="stMarkdownContainer"] {display:none}
}
"""
if S.trang_lon != NHANH:
    css += """[data-testid="stMain"] [data-testid="stMarkdownContainer"] {margin-bottom:0 !important}
[data-testid="stMain"] [data-testid="stMarkdownContainer"] > p:last-child {margin-bottom:0 !important}
"""
st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

# Máy tính: phóng hoặc thu bảng khung cho vừa kín màn hình mà không phải cuộn; không nhỏ hơn 78% để chữ còn đọc được.
VUA_MAN_HINH = """<script>
(() => {
  const co = () => {
    const b = document.querySelector('.st-key-bang');
    if (!b) return;
    const k = [...b.querySelectorAll('[class*="st-key-khung_"]')];
    k.forEach(x => x.style.minHeight = '');
    b.style.zoom = 1;
    if (innerWidth < 1000) return;
    const day = x => x.getBoundingClientRect().bottom, cuoi = () => Math.max(...k.map(day));
    const cuon = document.querySelector('[data-testid="stMain"]')?.scrollTop || 0;
    for (let z = 1.6; z >= 0.77; z -= 0.02) {
      b.style.zoom = z;
      if (cuoi() + cuon <= innerHeight - 50) break;
    }
    // kéo khung cuối mỗi cột xuống sát đáy màn hình cho ba cột bằng nhau
    const het = Math.max(cuoi(), innerHeight - 50 - cuon), theoCot = new Map(k.map(x => [Math.round(x.getBoundingClientRect().left), x]));
    theoCot.forEach(x => {
      const o = x.getBoundingClientRect();
      x.style.minHeight = (o.height + het - o.bottom) * x.offsetHeight / o.height + 'px';
    });
  };
  let cho;
  const hen = () => { clearTimeout(cho); cho = setTimeout(co, 60); };
  window.__a03?.();
  const m = new MutationObserver(hen);
  m.observe(document.querySelector('[data-testid="stMain"]') || document.body, {childList: true, subtree: true, characterData: true});
  addEventListener('resize', hen);
  window.__a03 = () => { m.disconnect(); removeEventListener('resize', hen); };
  co(); document.fonts.ready.then(co);
})();
</script>"""

# ---------- Menu, Tổng quan, danh sách người bệnh ----------
MENU = {"Ca bệnh": {CA_BENH: ":material/dashboard:", NHANH: ":material/grid_view:", BIEU_MAU: ":material/table_view:", DU_PHIEU: ":material/description:"},
        "Cả khoa": {"Tổng quan khoa": ":material/home:", "Bệnh nhân": ":material/group:", "Thuốc": ":material/medication:",
                    "Báo cáo": ":material/fact_check:"}}


def sang_trang(t):
    S.trang_lon = t
    S.tim = ""


def mo_ho_so(ten):
    S.ca = ten
    S.trang_lon = CA_BENH
    S.tim = ""
    ve_dau()


@st.cache_data
def doc_tat_ca(_ds, dau_vet):
    return {ten: loi.doc_ca(t) for ten, t in _ds.items()}


def mot_nguoi(ten, ca_):
    """Thông tin một dòng trong danh sách. Chỉ lấy thẳng từ phiếu bằng code, không gọi AI."""
    g = ca_["phieu"]
    p, _, viec = doi_chieu(g, khoa_ca(g))

    def lay(muc):
        v = list(dict.fromkeys(o[muc] for o in p.values() if o.get(muc, "").strip()))
        return v[0] if len(v) == 1 else " / ".join(v)

    nghi = {c["nguon"][0][1] for c in viec if c["loai"].endswith("bất thường") and c["nguon"][0][0] == "CS-02"}
    so_do = [f":red[{t} {p['CS-02'][m]} ⚠]" if m in nghi else f"{t} {p['CS-02'][m]}" for m, t in
             (("Huyết áp", "HA"), ("Mạch", "Mạch"), ("SpO2", "SpO2"), ("Nhiệt độ", "Nhiệt độ")) if p["CS-02"].get(m, "").strip()]
    ts = p["PK-01"].get("Tiền sử bản thân", "")
    thuoc = [x for x in dict.fromkeys(re.findall(r"(?<!\w)[a-z]{6,}(?!\w)", ts.casefold()))]
    return {"ca": ten, "ten": lay("Họ và tên").title().replace("Người Bệnh Mô Phỏng", "Người bệnh mô phỏng"), "tuoi": lay("Tuổi"),
            "phong": lay("Phòng"), "chan_doan": re.sub(r"\s*\([A-Z]\d.*?\)", "", lay("Chẩn đoán")), "so_do": so_do, "thuoc": thuoc,
            "viec": viec, "cao": any(c["muc_do"] == "Cao" for c in viec), "phieu": p,
            "dien_bien": p["TD-01"].get("Diễn biến", "")}


def bang_nguoi(ds, k):
    rong = [2.3, .7, 2.3, 2.1, 1.9, 1.1]
    with st.container(key=f"bang_{k}", gap=None):
        with st.container(key=f"dau_{k}"):
            for c, t in zip(st.columns(rong), ["Người bệnh", "Tuổi", "Cần kiểm tra", "Chỉ số gần nhất", "Thuốc dùng ở nhà", ""]):
                c.markdown(f"**{t}**" if t else "&nbsp;")
        for n in ds:
            with st.container(key=f"dong_{k}_{n['ca'].split()[1]}"):
                c = st.columns(rong, vertical_alignment="center")
                c[0].markdown(f"**{n['ten']}**  \n:gray[{n['chan_doan']}]")
                c[1].markdown(n["tuoi"])
                viec = list(dict.fromkeys(x["loai"] for x in n["viec"]))
                c[2].markdown(("🔴 " if n["cao"] else "🟡 ") + ", ".join(viec) if viec else ":gray[Không có]")
                c[3].markdown(" · ".join(n["so_do"][:2] + [x for x in n["so_do"][2:] if "⚠" in x]) or "chưa ghi")
                c[4].markdown(", ".join(n["thuoc"]) or ":gray[chưa ghi]")
                c[5].button("Mở hồ sơ", key=f"mo_{k}_{n['ca']}", on_click=mo_ho_so, args=(n["ca"],), width="stretch")
        if not ds:
            st.markdown(":gray[Không có người bệnh nào khớp.]")


def trang_tong_quan(ds):
    can = sorted((n for n in ds if n["viec"]), key=lambda n: (not n["cao"], -len(n["viec"])))
    nay = datetime.now()
    st.markdown(f"Xin chào, Bác sĩ An · {['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ Nhật'][nay.weekday()]}, "
               f"{nay:%d/%m/%Y}")
    the = [(len(ds), "Người bệnh trong khoa", "#9cc6ea"), (len(can), "Người bệnh cần kiểm tra", "#eda9b2"),
           (sum(any(c["loai"] == THUOC for c in n["viec"]) for n in ds), "Có thuốc trùng nhóm dị ứng", "#f5b98d"),
           (sum(len(n["viec"]) for n in ds), "Chỗ ghi lệch hoặc bất thường", "#ecd07a")]
    for c, (so_, nhan, mau) in zip(st.columns(4), the):
        c.markdown(the_so(nhan, so_, "", mau), unsafe_allow_html=True)
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.markdown("**NGƯỜI BỆNH CẦN KIỂM TRA**", width="content")
        st.button("Xem tất cả →", type="tertiary", on_click=sang_trang, args=("Bệnh nhân",), width="content")
    bang_nguoi(can[:4], "tq")
    st.markdown("**DIỄN BIẾN MỚI NHẤT**")
    gio = sorted(((m.group(1), m.group(2), n) for n in ds if (m := re.match(r"(\d{1,2}:\d{2}):?\s*(.+)", n["dien_bien"]))),
                 key=lambda x: x[0], reverse=True)
    with st.container(key="bang_db", gap=None):
        for g, chu_db, n in gio[:3]:
            with st.container(key=f"dong_db_{n['ca'].split()[1]}"):
                c = st.columns([.6, 2.2, 5.6, 1.1], vertical_alignment="center")
                c[0].markdown(f"**{g}**")
                c[1].markdown(n["ten"])
                c[2].markdown(chu_db)
                c[3].button("Mở hồ sơ", key=f"mo_db_{n['ca']}", on_click=mo_ho_so, args=(n["ca"],), width="stretch")


def trang_thuoc(ds):
    st.markdown("Chép nguyên văn từ phiếu, không phải gợi ý của AI.")
    with st.container(key="bang_thuoc", gap=None):
        rong = [1.8, 3, 3.6, 1.8]
        with st.container(key="dau_thuoc"):
            for c, t in zip(st.columns(rong), ["Người bệnh", "Tiền sử và thuốc dùng ở nhà", "Chỉ định tại viện", "Lưu ý"]):
                c.markdown(f"**{t}**")
        for n in ds:
            with st.container(key=f"dong_thuoc_{n['ca'].split()[1]}"):
                c = st.columns(rong)
                c[0].button(n["ten"], key=f"mo_thuoc_{n['ca']}", type="tertiary", on_click=mo_ho_so, args=(n["ca"],))
                c[1].markdown(n["phieu"]["PK-01"].get("Tiền sử bản thân") or "chưa ghi")
                c[2].markdown(n["phieu"]["TD-01"].get("Chỉ định") or "chưa ghi")
                g = tat_ca[n["ca"]]["phieu"]
                xem = S.get(f"thuoc_{khoa_ca(g)}", {})
                luu_y = [x for x in loi.canh_bao(g) if x["loai"] == THUOC]
                c[3].markdown("  \n".join(f":red[⚠ Trùng nhóm dị ứng] ({xem.get(x['mo_ta'], 'chưa xem')})" for x in luu_y) or ":gray[Không có]")


def trang_bao_cao(ds):
    st.markdown("Mọi chỗ các phiếu ghi lệch, số bất thường và thuốc trùng nhóm dị ứng mà công cụ tìm được.")
    dong = []
    for n in ds:
        g = tat_ca[n["ca"]]["phieu"]
        con_lai = {c["loai"] for c in n["viec"]}
        for c in loi.canh_bao(g):
            dong.append({"Người bệnh": n["ten"], "Loại": c["loai"], "Mức": c["muc_do"], "Chi tiết": c["mo_ta"][:1].upper() + c["mo_ta"][1:],
                         "Trạng thái": "Chưa xem" if c["loai"] in con_lai else
                         "Chờ thống nhất cân nặng, chiều cao" if c["loai"] == "BMI không khớp" and con_lai & {"Cân nặng không khớp", "Chiều cao không khớp"}
                         else "Đã xem"})
    st.dataframe(dong, hide_index=True, width="stretch", height=min(38 * (len(dong) + 1), 560),
                 column_config={"Chi tiết": st.column_config.TextColumn(width="large")})


with st.sidebar:
    st.markdown(f"<div class='hieu'>{LOGO}<div><b>A03 Copilot</b></div></div>", unsafe_allow_html=True)
    st.markdown("<div class='hop_khoa'><b>Khoa Nội</b><small>Tiếp nhận · Bản demo, dữ liệu mô phỏng</small></div>", unsafe_allow_html=True)
    for nhom_menu, cac_trang in MENU.items():
        st.markdown(f"<div class='muc_menu'>{nhom_menu}</div>", unsafe_allow_html=True)
        for t, hinh in cac_trang.items():
            st.button(t, icon=hinh, key=f"menu_{t}", type="primary" if t == S.trang_lon else "tertiary", width="stretch",
                      on_click=sang_trang, args=(t,), help=t if S.trang_lon == NHANH else None)

if S.trang_lon in MENU["Cả khoa"]:
    tat_ca = doc_tat_ca(ds_ca, tuple((str(t), t.stat().st_mtime) for t in ds_ca.values()))
    nguoi = [mot_nguoi(ten, c) for ten, c in tat_ca.items()]
    canh = [n for n in nguoi if n["viec"]]
    with st.container(horizontal=True, vertical_alignment="center", key="thanh"):
        st.markdown(f"<div class='hieu'><div><b>{S.trang_lon}</b></div></div>", unsafe_allow_html=True, width="stretch")
        st.text_input("Tìm", key="tim", placeholder="Tìm người bệnh, chẩn đoán, thuốc…", label_visibility="collapsed", width=300)
        with st.popover(str(len(canh)), icon=":material/notifications:", width="content"):
            st.markdown("**Người bệnh có chỗ cần kiểm tra**" if canh else "Không có gì cần kiểm tra.")
            for n in canh:
                st.button(f"{n['ten']}: {len(n['viec'])} chỗ", key=f"mo_chuong_{n['ca']}", type="tertiary", on_click=mo_ho_so, args=(n["ca"],))
        st.markdown("**BS. An**", width="content")
    with st.container(key="trang_chinh", gap="small"):
        tim = loi.chuan(S.get("tim", ""))
        if tim:
            thay = [n for n in nguoi if tim in loi.chuan(" ".join([n["ten"], n["chan_doan"], n["tuoi"], *n["thuoc"],
                                                                  n["phieu"]["TD-01"].get("Chỉ định", "")]))]
            st.markdown(f"### Tìm thấy {len(thay)} người bệnh")
            bang_nguoi(thay, "tim")
        elif S.trang_lon == "Bệnh nhân":
            st.markdown(f"{len(nguoi)} người bệnh trong khoa")
            bang_nguoi(nguoi, "bn")
        else:
            {"Tổng quan khoa": trang_tong_quan, "Thuốc": trang_thuoc, "Báo cáo": trang_bao_cao}[S.trang_lon](nguoi)
    st.caption("Mọi người bệnh ở đây là ca mô phỏng, chưa có người chuyên môn duyệt. Bác sĩ An là tên minh họa. "
               "Công cụ chỉ gom và đối chiếu thông tin, không chẩn đoán, không gợi ý điều trị.")
    st.stop()

# ---------- Trang hồ sơ ----------
trang = S.trang_lon
with dau_trang:
    if trang == NHANH:
        with st.container(horizontal=True, vertical_alignment="center", key="thanh"):
            st.markdown(f"<div class='hieu'>{LOGO}<div><b>Tóm tắt bệnh án</b><span>Có dẫn nguồn · Khoa Nội</span></div></div>",
                        unsafe_allow_html=True, width="content")
            with st.popover("Cách tóm tắt", width="content"):
                giai_thich()
            st.selectbox("Người bệnh", list(ds_ca), key="ca", on_change=ve_dau, label_visibility="collapsed", width="stretch")
            st.download_button("Tải tóm tắt", ban_tai(), "tom_tat.md", type="primary", disabled=bool(con), width="content",
                               help=f"Còn {len(con)} chỗ cần kiểm tra trước khi tải." if con else None)
    else:
        with st.container(horizontal=True, vertical_alignment="center", key="thanh"):
            st.markdown(f"<div class='dau_ca'><h1>{'Tóm tắt tiếp nhận' if trang == CA_BENH else trang}</h1><div>Bản nháp có dẫn nguồn</div></div>",
                        unsafe_allow_html=True, width="stretch")
            with st.popover("Cách tóm tắt", width="content"):
                giai_thich()
            st.selectbox("Người bệnh", list(ds_ca), key="ca", on_change=ve_dau, label_visibility="collapsed", width=330)
    st.container(key="nguoi_benh").markdown(
        f"**{hien('Họ và tên')}** <span class='the_ma'>{ca['ten'].split(' – ')[0]}</span> · {hien('Giới tính')} · {hien('Tuổi')} tuổi · Phòng {hien('Phòng')} · "
        f"Giường {hien('Giường')} · **Chẩn đoán:** {hien('Chẩn đoán')} · **Dị ứng:** {hien('Dị ứng')}", unsafe_allow_html=True)
if not dung_ai:
    with st.container(horizontal=True, vertical_alignment="center"):
        st.info(f"Chưa dùng được AI ({S[khoa]['loi']}). Các khung đang chép nguyên câu từ phiếu.")
        if ai:
            st.button("Thử gọi AI lại", on_click=S.pop, args=(khoa,), width="content")

if trang == CA_BENH:
    trang_ca()
elif trang == BIEU_MAU:
    with st.container(key="tam_nhap"):
        bang_nhap(cac_muc())
elif trang == DU_PHIEU:
    trang_phieu()
elif S.phong:
    if S.phong in ("kiem", "goc", "chi_so"):
        khung(S.phong)
    else:
        a, b = st.columns([3, 2])
        with a:
            khung(S.phong)
        with b:
            khung("goc")
else:
    with st.container(key="bang"):
        for cot, cac_ma in zip(st.columns(3, gap="small"), COT):
            with cot.container(gap="xsmall"):
                for ma in cac_ma:
                    khung(ma)
    st.html(VUA_MAN_HINH, unsafe_allow_javascript=True)
st.caption(("AI tóm tắt, cần người đọc kiểm tra lại. " if dung_ai else "") + "Ca bệnh mô phỏng" +
           (f", đã duyệt bởi {ca['duyet']}. " if ca.get("duyet") else ", chưa có người chuyên môn duyệt. ") +
           "Công cụ chỉ gom và đối chiếu thông tin, không chẩn đoán, không gợi ý điều trị. Phiếu gốc không bị sửa.")
