import copy
import hashlib
import html
import json
import re
from pathlib import Path

import streamlit as st

import loi

GOC = Path(__file__).parent
TEN = {"PK-04": "Phiếu cấp cứu", "HC-02": "Giấy nhập viện", "CD-02": "Phiếu xét nghiệm",
       "PK-01": "Phiếu khám vào viện", "PK-07": "Phiếu điều dưỡng", "DD-03": "Phiếu dinh dưỡng",
       "CS-02": "Phiếu chăm sóc", "TD-01": "Phiếu điều trị"}
KHOI = {"Vì sao vào viện": ["Lý do vào viện", "Bệnh sử"],
        "Bệnh sẵn có và thuốc đang dùng": ["Tiền sử", "Thuốc đang dùng"],
        "Khám và xét nghiệm": ["Khám và diễn biến", "Cận lâm sàng"],
        "Đang điều trị và chăm sóc": ["Điều trị", "Chăm sóc"]}
SINH_HIEU = ["Mạch", "Nhiệt độ", "Huyết áp", "Nhịp thở", "SpO2"]
O_SO = ["Tuổi", "Cân nặng (kg)", "Chiều cao (cm)", *loi.KHOANG]
THUOC = "Thuốc trùng nhóm dị ứng"

st.set_page_config(page_title="Tóm tắt bệnh án", page_icon="📋", layout="wide", initial_sidebar_state="collapsed")
# nút hiện đủ chữ, không cắt bằng dấu ba chấm
st.markdown("""<style>
.block-container {padding-top:4rem; max-width:1100px}
[data-testid="stVerticalBlock"] {gap:.6rem}
button[kind="tertiary"], button[kind="tertiary"] * {white-space:normal !important; overflow:visible !important;
  text-overflow:clip !important; text-align:left !important; -webkit-line-clamp:unset !important}
button[kind="tertiary"] {min-height:0 !important; padding:.1rem 0 !important; height:auto !important}
</style>""", unsafe_allow_html=True)

# ---------- Phần kỹ thuật, ẩn ở thanh bên ----------
ds_ca = {loi.doc_ca(t)["ten"]: t for t in sorted((GOC / "ca").glob("*.json"))}
ai = loi.cau_hinh_ai()
with st.sidebar:
    st.subheader("Dành cho nhóm phát triển")
    may = st.radio("Cách đọc phiếu", ["AI", "Quy tắc (không AI)"], index=0 if ai else 1, disabled=not ai)
    st.caption(f"{ai[0]}, thử lần lượt: {', '.join(ai[3])}" if ai else f"Chưa có khóa API trong tệp {loi.TEP_KHOA.name}")
    goi_lai = st.button("Gọi AI lại") if ai else False
dung_ai = bool(ai) and may == "AI"

ca = loi.doc_ca(ds_ca[st.selectbox("Người bệnh", list(ds_ca), label_visibility="collapsed")])
goc = ca["phieu"]
khoa = hashlib.md5(json.dumps([goc, may, ai and ai[3]], ensure_ascii=False).encode()).hexdigest()[:10]
loi_ai = st.session_state.setdefault("loi_ai", {})  # nhớ lỗi để không tự gọi lại sau mỗi lần bấm
if khoa in loi_ai:
    goi_lai = st.button("Thử gọi AI lại", key="thu_lai") or goi_lai
if (khoa not in st.session_state and khoa not in loi_ai) or (dung_ai and goi_lai):
    try:
        with st.spinner("AI đang đọc 8 phiếu..."):
            st.session_state[khoa] = loi.trich_ai(goc, goi_lai) if dung_ai else loi.trich_quy_tac(goc)
        if loi_ai.pop(khoa, None):
            st.rerun()
    except loi.LoiAI as e:
        loi_ai[khoa] = str(e)
if khoa in loi_ai:
    st.warning(f"Chưa dùng được AI: {loi_ai[khoa]}. " + (
        "Đang hiện kết quả AI lần trước." if khoa in st.session_state else "Đang hiện bản chép câu theo quy tắc."))
    dung_ai = khoa in st.session_state
dat, bi_loai = loi.kiem_nguon(st.session_state.get(khoa) or loi.trich_quy_tac(goc), goc)
sot = loi.chua_nhac(dat, goc)

# ---------- Lựa chọn của người xem ----------
# (mã phiếu hoặc None nếu áp dụng mọi phiếu, tên ô) -> giá trị đúng
sua = st.session_state.setdefault(f"sua_{khoa}", {})
thuoc_da_xem = st.session_state.setdefault(f"thuoc_{khoa}", {})
phieu = copy.deepcopy(goc)
for (ma_sua, muc), v in sua.items():
    for ma, o in phieu.items():
        if ma_sua in (None, ma) and o.get(muc, "").strip():
            o[muc] = v
# Cảnh báo thuốc luôn tính trên phiếu GỐC: chọn "không dị ứng" không làm nó tự biến mất.
cb_thuoc = [c for c in loi.canh_bao(goc) if c["loai"] == THUOC]
cb_khac = [c for c in loi.canh_bao(phieu) if c["loai"] != THUOC]
# BMI tính từ cân nặng, chiều cao: chỉ hỏi khi hai số này đã thống nhất
if any(c["loai"] in ("Cân nặng không khớp", "Chiều cao không khớp") for c in cb_khac):
    cb_khac = [c for c in cb_khac if c["loai"] != "BMI không khớp"]
con_thuoc = [c for c in cb_thuoc if c["mo_ta"] not in thuoc_da_xem]
con = sorted(cb_khac + con_thuoc, key=lambda c: c["muc_do"] != "Cao")


def ten_hoa(s):
    for ma, t in TEN.items():
        s = s.replace(ma, t)
    return s


def dau_thuoc(d):
    """Dấu đi kèm thuốc trùng nhóm dị ứng, luôn hiện kể cả khi đã quyết định."""
    for c in cb_thuoc:
        cau = loi.chuan(c["cau"])
        if any((n["phieu"], n["muc"]) == tuple(c["nguon"][1])
               and (loi.chuan(n["trich"]) in cau or cau in loi.chuan(n["trich"])) for n in d["nguon"]):
            return f"⚠️ trùng nhóm dị ứng ({thuoc_da_xem.get(c['mo_ta'], 'chưa xem')})"
    return ""


def nghia(cau):
    """Nghĩa của các chữ viết tắt có trong câu, lấy từ bảng 1 của VIET_TAT.md."""
    bang = (GOC / "VIET_TAT.md").read_text(encoding="utf-8").split("## 1.")[1].split("## 2.")[0]
    dong = [[o.strip() for o in d.strip("|").split("|")] for d in bang.splitlines() if d.startswith("| ")][1:]
    return "  \n".join(f"**{t}**: {day}. {don}." for t, day, don in dong if re.search(rf"\b{t}\b", cau)) or None


def dat_sua(ma, muc, v):
    sua[(ma, muc)] = v


@st.dialog("Phiếu gốc", width="large")
def xem_phieu(nguon, trich=()):
    """Hiện phiếu gốc, tô sáng ô nguồn và câu gốc."""
    for ma in dict.fromkeys(m for m, _ in nguon):
        dong = []
        for muc, v in goc[ma].items():
            nd, nen = html.escape(v) or "<i style='opacity:.5'>(bỏ trống)</i>", ""
            if (ma, muc) in nguon:
                nen = "background:rgba(255,193,7,.18);"
                for t in {html.escape(t) for t in trich}:
                    if t and t in nd:
                        nd = nd.replace(t, f"<mark>{t}</mark>", 1)
            dong.append(f"<tr style='{nen}'><td style='width:34%;opacity:.75;vertical-align:top'>"
                        f"{html.escape(muc)}</td><td>{nd}</td></tr>")
        st.markdown(f"**{TEN[ma]}** :gray[({ma})]")
        st.markdown("<table style='width:100%'>" + "".join(dong) + "</table>", unsafe_allow_html=True)


def nhap_khac(ma, muc, k, nhan):
    with st.popover(nhan):
        with st.form(f"f_{k}", border=False):
            v = st.text_input(f"{muc} đúng là")
            if st.form_submit_button("Lưu") and v.strip():
                if muc in O_SO and loi.so(v) is None:
                    st.error("Ô này cần một con số.")
                else:
                    dat_sua(ma, muc, v.strip())
                    st.rerun()


# ---------- Đầu trang: người bệnh ----------
def gia_tri(muc):
    """Giá trị nếu các phiếu thống nhất, None nếu lệch, '' nếu không phiếu nào ghi."""
    v = [o[muc] for o in phieu.values() if o.get(muc, "").strip()]
    if not v:
        return ""
    ham = loi.doc_di_ung if muc == "Dị ứng" else loi.chuan
    return max(v, key=len) if len({ham(x) for x in v}) == 1 else None


def hien(muc):
    v = gia_tri(muc)
    return ":red[chưa thống nhất]" if v is None else (v or "chưa ghi")


st.subheader(hien("Họ và tên"))
st.markdown(f"{hien('Giới tính')}, {hien('Tuổi')} tuổi · Phòng {hien('Phòng')}, giường {hien('Giường')}  \n"
            f"**Chẩn đoán:** {hien('Chẩn đoán')}  \n**Dị ứng:** {hien('Dị ứng')}")
sh = []
for muc in SINH_HIEU:
    v = [o[muc] for o in phieu.values() if o.get(muc, "").strip()]
    if v:
        sh.append(f"{muc} **{' → '.join(dict.fromkeys(v))}**")
if sh:
    st.markdown(" · ".join(sh), help="Từ trái sang phải: lúc cấp cứu, lúc khám vào viện, lúc theo dõi sau đó.")

# ---------- 1. Việc cần quyết định ----------
if con:
    st.markdown(f"#### Cần bạn xem: {len(con)} việc")
else:
    st.success("Không còn điểm nào cần xem lại theo các quy tắc hiện có.")
for c in con:
    k = hashlib.md5((khoa + c["loai"] + c["mo_ta"]).encode()).hexdigest()[:8]
    ma0, muc = c["nguon"][0]
    with st.container(border=True):
        trai, phai = st.columns([2, 3], vertical_alignment="center")
        nut = phai.container(horizontal=True)
        dau = "🔴" if c["muc_do"] == "Cao" else "🟡"
        if c["loai"] == THUOC:
            ma_t, muc_t = c["nguon"][1]
            thuoc = next(x for x in loi.tach_cau(goc[ma_t][muc_t]) if x in c["mo_ta"])
            trai.markdown(f"{dau} **Thuốc trùng nhóm dị ứng**  \n{thuoc}")
            with nut:
                if st.button("Cần đổi thuốc", key=f"d_{k}", type="primary"):
                    thuoc_da_xem[c["mo_ta"]] = "Cần đổi thuốc"
                    st.rerun()
                with st.popover("Vẫn giữ"):
                    with st.form(f"f_{k}", border=False):
                        ly_do = st.text_input("Lý do giữ")
                        if st.form_submit_button("Lưu") and ly_do.strip():
                            thuoc_da_xem[c["mo_ta"]] = f"Giữ thuốc, lý do: {ly_do.strip()}"
                            st.rerun()
        elif c["loai"] == "BMI không khớp":
            dung = "Không" if loi.chuan(phieu[ma0][muc]) == "có" else "Có"
            trai.markdown(f"{dau} **{muc}** đang chọn “{phieu[ma0][muc]}”, tính ra {c['mo_ta'].split()[-1]}")
            nut.button(f"Sửa thành “{dung}”", key=f"s_{k}", on_click=dat_sua, args=(ma0, muc, dung))
        elif c["loai"].endswith("bất thường"):
            trai.markdown(f"{dau} **{muc}** ghi “{phieu[ma0][muc]}”, có thể gõ nhầm")
            with nut:
                nhap_khac(ma0, muc, k, "Nhập lại số đúng")
        else:
            trai.markdown(f"{dau} **{muc}** ghi lệch nhau, đâu là đúng?")
            # gộp các phiếu ghi cùng một ý, giữ cách ghi đầy đủ nhất
            gom = {}
            for ma, _ in c["nguon"]:
                v = phieu[ma][muc]
                gom.setdefault(loi.doc_di_ung(v) if muc == "Dị ứng" else loi.chuan(v), []).append((v, TEN[ma]))
            lua = {max((v for v, _ in x), key=len): [t for _, t in x] for x in gom.values()}
            with nut:
                for j, (v, o_dau) in enumerate(lua.items()):
                    noi = o_dau[0] if len(o_dau) == 1 else f"{len(o_dau)} phiếu"
                    st.button(f"**{v}** :gray[{noi}]", key=f"c_{k}_{j}", on_click=dat_sua, args=(None, muc, v),
                              help="Ghi ở: " + ", ".join(o_dau))
                nhap_khac(None, muc, k, "Nhập khác")
        if nut.button("Phiếu gốc", key=f"x_{k}", type="tertiary"):
            xem_phieu(c["nguon"])

da_xem = [f"{muc}: {v}" for (_, muc), v in sua.items()] + [f"{ten_hoa(m)} → {v}" for m, v in thuoc_da_xem.items()]
if da_xem:
    with st.expander(f"Đã quyết định {len(da_xem)} việc"):
        st.markdown("\n".join(f"- {x}" for x in da_xem))
        if st.button("Làm lại từ đầu"):
            sua.clear()
            thuoc_da_xem.clear()
            st.rerun()

# ---------- 2. Tóm tắt ----------
st.markdown("#### Tóm tắt")
st.caption("Bấm vào một ý để xem câu gốc trong phiếu." +
           (f" Tóm tắt bởi AI ({dat[0]['mo_hinh']}), cần người đọc kiểm tra lại." if dung_ai and dat else " Bản này đang chép câu theo quy tắc, chưa dùng AI."))
cot = st.columns(2, gap="large")
for n, (ten, nhom) in enumerate(KHOI.items()):
    with cot[n % 2]:
        st.markdown(f"**{ten}**")
        da_hien = set()  # hai phiếu ghi y hệt nhau thì chỉ hiện một lần
        for i, d in enumerate(dat):
            if (d["nhom"], loi.chuan(d["noi_dung"])) in da_hien:
                continue
            da_hien.add((d["nhom"], loi.chuan(d["noi_dung"])))
            chu = {"Đánh giá đau": "Đau: ", "Hô hấp": "Hô hấp: ",
                   "Nội dung chỉ định": "Chỉ định xét nghiệm: "}.get(
                "" if dung_ai else d["nguon"][0]["muc"], "") + d["noi_dung"]
            if dau_thuoc(d):
                chu += f" :red[{dau_thuoc(d)}]"
            if d["nhom"] in nhom and st.button(chu, key=f"y_{khoa}_{i}", type="tertiary", help=nghia(chu)):
                xem_phieu([(n["phieu"], n["muc"]) for n in d["nguon"]], [n["trich"] for n in d["nguon"]])
nang = [s for s in sot if s["quan_trong"]]
if nang:
    st.warning("**AI chưa tóm tắt đủ, cần đọc thêm:**\n" + "\n".join(f"- {s['cau']} ({TEN[s['phieu']]})" for s in nang))
if len(sot) > len(nang):
    with st.expander(f"{len(sot) - len(nang)} câu khác chưa có đủ trong tóm tắt"):
        st.markdown("\n".join(f"- {s['cau']} ({TEN[s['phieu']]})" for s in sot[len(nang):]))

# ---------- 3. Xuất ----------
dien = [o for o in loi.o_trung(phieu) if o["Đề xuất"]]
dong = [f"# {ca['ten']}", "", "CA MÔ PHỎNG. Bản nháp do công cụ tổng hợp.", ""]
for nhom in loi.NHOM:
    y = [d for d in dat if d["nhom"] == nhom]
    if y:
        dong += [f"## {nhom}"] + [f"- {d['noi_dung']} [{'; '.join(n['phieu'] + ', ' + n['muc'] for n in d['nguon'])}] {dau_thuoc(d)}".rstrip() for d in y] + [""]
if da_xem:
    dong += ["## Người xem đã quyết định"] + [f"- {x}" for x in da_xem] + [""]
if dien:
    dong += ["## Ô trống có thể điền"] + [f"- {TEN[o['Phiếu']]}, {o['Ô trống']}: {o['Đề xuất']}" for o in dien] + [""]
if sot:
    dong += ["## Câu chưa có đủ trong tóm tắt"] + [f"- {s['cau']} [{s['phieu']}, {s['muc']}]" for s in sot]
st.divider()
if dien:
    with st.expander(f"Có {len(dien)} ô trống lấy được từ phiếu khác, không phải gõ lại"):
        st.markdown("\n".join(f"- {TEN[o['Phiếu']]}, **{o['Ô trống']}**: {o['Đề xuất']} "
                              f":gray[(từ {TEN[o['Nguồn']]})]" for o in dien))
st.download_button(f"Xem xong {len(con)} việc ở trên để tải" if con else "Tải bản tóm tắt",
                   "\n".join(dong), "tom_tat.md", type="primary", disabled=bool(con))
st.caption("Ca bệnh mô phỏng" + (f", đã duyệt bởi {ca['duyet']}. " if ca.get("duyet") else ", chưa có người chuyên môn duyệt. ") +
           "Công cụ chỉ gom và đối chiếu thông tin, không chẩn đoán, không gợi ý điều trị. "
           "Phiếu gốc không bị sửa.")

# ---------- Chấm điểm (thanh bên) ----------
with st.sidebar:
    y, kq = loi.cham(dat, loi.canh_bao(goc), ca["dap_an"])
    st.markdown(f"**So với đáp án soạn sẵn**\n- Ý có trong tóm tắt: {sum(r['Có nhắc'] for r in y)}/{len(y)}\n"
                f"- Ý xếp đúng nhóm: {sum(r['Đúng nhóm'] for r in y)}/{len(y)}\n"
                f"- Lỗi cài sẵn bắt được: {len(kq['bat_duoc'])}/{len(ca['dap_an']['canh_bao'])}\n"
                f"- Báo thừa: {len(kq['bao_thua'])}\n- Ý bị loại vì sai câu gốc: {len(bi_loai)}")
    st.caption("Đáp án và quy tắc cùng một người soạn, nên điểm này chưa chứng minh công cụ đúng với bệnh án thật.")
