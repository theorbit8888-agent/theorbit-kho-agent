#!/usr/bin/env python3
"""ĐƠN VỀ ĐỔI TRÊN NHANH — bot TỰ BẤM trên Nhanh (video chủ shop 27/11/2026, phút 9:00–9:50; SOP_NHANH_HOAN_DOI.md mục B;
bài dạy /day D010 30/11/2026).

Khi nào: đơn đổi hàng sau giao (ticket DHS) — hàng khách gửi trả đã về kho → cần đơn "Khách trả lại hàng" trên Nhanh để
Nhanh cộng tồn món khách trả.
  • Ticket ở bước "Chờ nhập kho QLBH" → nút "🤖 Bot tạo đơn về trên Nhanh"
  • Hoặc gõ  /dondoi_ve <mã đơn gốc> <SKU khách trả> [SL]   (nhóm Kho / Đổi trả). VD /dondoi_ve 261116EH0UXTJK JS-G3-ORLYMBIT-XL 1
Bot kiểm trước (chỉ đọc Nhanh) → thẻ xác nhận → người bấm ✅ → bot mở Chrome riêng (hồ sơ nhanh.py, đã đăng nhập) làm y video:
  1. nhanh.vn/order/manage/add2?businessId=…&idReturn=<ID gốc>  (= menu ≡ › "Tạo phiếu trả hàng" ở đơn gốc)
     → trang đã điền sẵn "Khách trả lại hàng" + ID gốc + món của đơn gốc
  2. kiểm kho KHO TỔNG - CN QUẬN 2, kiểm món = món khách trả (sửa SL nếu trả ít hơn)
  3. nhãn "Đơn về_Đổi", ghi chú = mã đơn sàn, tick "Tự vận chuyển", chiết khấu 100% (đơn đổi không trả tiền khách)
  4. chọn "Xem chi tiết" → (F9) Lưu  → lấy ID đơn về   (ô/nút dò trên trang thật 30/11/2026)
  5. trạng thái Thành công ngay trên form (ô cuối trang; Nhanh ghi hướng dẫn "đã nhận hàng → Thành công") → Nhanh cộng tồn.
     Lưu xong trang chi tiết chưa thấy Thành công → dự phòng như video: Danh sách › Thao tác › Đổi trạng thái
  6. lần đồng bộ sau: Nhanh có phiếu nhập trả "Trả từ đơn: <ID gốc>" → nhap_hoan.py tự đóng ticket
CÔNG TẮC (chủ shop chốt): chưa bật → bot chỉ ĐIỀN FORM + CHỤP MÀN HÌNH gửi nhóm, KHÔNG bấm Lưu (kho tự bấm Lưu + đổi
trạng thái). Chủ shop gõ "/dondoi_ve bat" khi đã xem vài lần đúng; "/dondoi_ve tat" để tắt. File logs/don_ve_bat.
KHÔNG làm: kiện tráo/lỗi/thiếu (khiếu nại HHV) · Nhanh chưa thấy đơn gốc / đã có phiếu nhập trả hoặc đơn trả · hàng sàn
hoàn (giao thất bại, trả hàng hoàn tiền → "Nhập hoàn kho", mục A) · đơn gốc nhiều món mà bot không bỏ được món thừa.
Lỗi ở bước nào → dừng, chụp màn hình, KHÔNG Lưu (bước nào chưa chắc thì không bấm).

  python3 tools/don_ve.py chay DV-xxxx        # (bot tự gọi sau khi bấm ✅) chạy 1 việc
  python3 tools/don_ve.py xem                 # in sổ việc
"""
import json, os, re, sys, time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orbit_tg as TG  # noqa: E402
import ticket as TK  # noqa: E402
import nhanh as NH  # noqa: E402

ROOT = TK.ROOT
STATE_F = os.path.join(ROOT, "logs", "don_ve.json")
BAT_F = os.path.join(ROOT, "logs", "don_ve_bat")
ANH_D = os.path.join(ROOT, "logs", "don_ve")
KHO_TEN = "KHO TỔNG - CN QUẬN 2"
NHAN = "Đơn về_Đổi"
TRE_PHUT = 15   # đã Lưu mà sau ngần này phút Nhanh chưa có phiếu nhập trả → báo kho kiểm tay
esc, tsend, tedit, answer, ten = TK.esc, TK.tsend, TK.tedit, TK.answer, TK.ten
DONG = ("huy", "loi", "xem", "xong")   # việc đã kết thúc (xem = đã điền form xem trước, kho làm tiếp tay)


def now():
    return datetime.now()


def bat():
    return os.path.exists(BAT_F)


def st_doc():
    try:
        return json.load(open(STATE_F, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def st_ghi(st):
    os.makedirs(os.path.dirname(STATE_F), exist_ok=True)
    tmp = STATE_F + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_F)


def _sku(x):
    return re.sub(r"\s+", "", str(x or "")).upper()


# ======================= kiểm trước (chỉ đọc) =======================
def _xau_09(*ds):
    """Kiện hoàn của các đơn này (đơn gốc + đơn đi đổi) ở bảng 09 bị ghi lỗi/tráo/thiếu, HOẶC kho đã ghi trạng thái
    HOÀN THÀNH / CHỜ XỬ LÝ (= đã nhập trên Nhanh, chủ shop chốt 30/11) → lý do không làm."""
    try:
        import nhap_hoan as NHH
        keys = {str(o.get(k) or "").lower() for o in ds if o for k in ("id", "ma_san", "mvd")} - {""}
        for r in TG.rows(TK.HOAN):
            mvd = NH.chuan_ma(r.get("MVĐ"))   # tem JT hoàn "<MVĐ>-001" → MVĐ đơn đi
            if keys & ({str(r.get(k) or "").lower() for k in ("MVĐ", "Đơn Nhanh")} | {mvd}):
                if NHH._xau(r):
                    return r.get("Tình trạng")
                if NHH.tt_tay(r):
                    return f"kho đã ghi {NHH.tt_tay(r)} (đã nhập trên Nhanh)"
    except Exception:
        pass
    return ""


def _khop_sku(sku, co):
    """Kho hay ghi thiếu tiền tố (VD 'DENIM-XANH-M' cho 'SO-B1-DENIM-XANH-M') → mã đầy đủ nếu khớp DUY NHẤT 1 món."""
    if sku in co:
        return sku
    gan = [k for k in co if k.endswith("-" + sku)]
    return gan[0] if len(gan) == 1 else ""


def kiem(ma, sku, sl=1, r=None, goc_sua=None, cho_loi=False):
    """→ (đơn Nhanh GỐC, None) nếu được làm; (None, lý do) nếu không. Đơn trả về có thêm _sku (mã đầy đủ) + _ghi (bot tự sửa gì).
    Kho hay ghi mã ĐƠN ĐI ĐỔI (kiện về bằng tem hoàn của đơn đi, bảng 09 cột "Đơn Nhanh") → bot tự lần ra đơn gốc qua
    ghi chú "<mã gốc>-Đổi hàng" của đơn đi (nhanh.doi_hang).
    goc_sua: mã gốc đúng khi ghi chú gõ nhầm (nhanh.don_gan_dung). cho_loi: kiện đổi KHÔNG NGUYÊN VẸN vẫn tạo đơn về
    (chủ shop chốt 02/12/2026: "tạo đơn về rồi xuất khác") — tráo / thiếu vẫn chặn."""
    sku = _sku(sku)
    if not ma or not sku:
        return None, "thiếu mã đơn gốc hoặc SKU khách trả"
    if r is not None and str(r.get("Tình trạng hàng hoàn") or "") in TK.XAU and not (cho_loi and r.get("Tình trạng hàng hoàn") == TK.XAU[0]):
        return None, f"kiện hoàn ghi <b>{esc(r.get('Tình trạng hàng hoàn'))}</b> → không tạo đơn về, xử lý khiếu nại (ticket HHV)"
    o = NH.don_theo_ma(ma)
    if not o:
        return None, (f"Nhanh chưa thấy đơn <b>{esc(ma)}</b> (dữ liệu Nhanh lúc {esc(NH.meta().get('dong_bo') or '?')}). "
                      "Đơn sàn chưa về Nhanh thì Tải đơn trước, hoặc gõ đúng mã đơn sàn / ID Nhanh")
    ghi, di = [], None
    if o.get("goc_doi"):   # mã kho ghi là ĐƠN ĐI ĐỔI → dùng đơn gốc
        di = o
        o = NH.don_theo_ma(goc_sua or o["goc_doi"])
        if not o:
            return None, (f"<b>{esc(ma)}</b> là đơn đi đổi (ID {esc(di['id'])}) của đơn gốc <b>{esc(di['goc_doi'])}</b>, nhưng dữ liệu "
                          "Nhanh của bot (14 ngày) chưa có đơn gốc → kho tạo tay theo SOP mục B, hoặc chờ đồng bộ rồi gõ lại "
                          f"<code>/dondoi_ve {esc(di['goc_doi'])} {esc(sku)}</code>")
        ghi.append(f"{ma} là đơn đi đổi → dùng đơn gốc {o['ma_san'] or o['id']} (ID {o['id']})"
                   + (f" — ghi chú đơn đi gõ nhầm '{di['goc_doi']}'" if goc_sua else ""))
    elif o.get("tra_tu"):   # mã kho ghi là chính đơn về / đơn trả
        return None, f"<b>{esc(ma)}</b> đã là đơn trả/đơn về (trả từ đơn {esc(o['tra_tu'])}) → không tạo nữa"
    xau = _xau_09(o, di)
    if xau and cho_loi and "không nguyên" in xau.lower() and not re.search(r"tráo|thiếu", xau, re.I):
        xau = ""   # kiện đổi bị lỗi: vẫn tạo đơn về, xuất khác sau (02/12/2026)
    if xau:
        return None, (f"bảng 09: <b>{esc(xau)}</b> → không tạo đơn về" if "kho đã ghi" in xau else
                      f"kiện hoàn của đơn này ghi <b>{esc(xau)}</b> ở bảng 09 → không tạo đơn về, xử lý khiếu nại (ticket HHV)")
    if o["ma_san"].upper().endswith("R") or o.get("st") in (71, 72, 74):
        return None, (f"đơn {esc(o['ma_san'] or o['id'])} là đơn trả / hàng sàn hoàn ({esc(o.get('st_ten') or o.get('st'))}) → "
                      "dùng \"Nhập hoàn kho\" trên Nhanh (SOP mục A), không dùng lệnh này")
    da_ve = [x for x in NH.orders().values() if x.get("tra_tu") == o["id"]]
    if da_ve:
        return None, (f"đơn gốc {esc(o['ma_san'] or o['id'])} đã có đơn về <b>{esc(da_ve[0]['id'])}</b> "
                      f"({esc(da_ve[0].get('st_ten') or da_ve[0].get('st'))}) → không tạo nữa (tránh cộng tồn 2 lần)")
    try:
        import nhap_hoan as NHH
        ok, ly = NHH.Nhanh().da_nhap(None, o["id"])
    except Exception as e:
        ok, ly = None, str(e)
    if ok:
        return None, f"Nhanh đã nhập trả đơn này rồi ({esc(ly)}) → không tạo nữa (tránh cộng tồn 2 lần)"
    co = {}
    for p in o.get("sp") or []:
        co[_sku(p.get("ma"))] = co.get(_sku(p.get("ma")), 0) + int(p.get("sl") or 1)
    du = _khop_sku(sku, co)
    if not du:
        return None, (f"đơn gốc {esc(o['ma_san'] or o['id'])} không có <b>{esc(sku)}</b> (đơn có: "
                      f"{esc(', '.join(f'{k}×{v}' for k, v in co.items()) or 'trống')}). "
                      "Ghi SKU khách TRẢ VỀ (món cũ), không phải món đổi sang")
    if du != sku:
        ghi.append(f"SKU {sku} → {du}")
    if int(sl) > co[du]:
        return None, f"đơn gốc chỉ có {co[du]} cái {esc(du)}, không trả {sl} được"
    for v in st_doc().values():
        if v.get("id_goc") == o["id"] and v.get("tt") not in ("huy", "loi"):
            return None, f"đơn này đã có việc {esc(v['id'])} ({esc(TT_TEN.get(v.get('tt'), v.get('tt')))}) — không tạo 2 lần"
    return {**o, "_sku": du, "_ghi": ghi, "_di": (di or {}).get("id", "")}, None


TT_TEN = {"cho": "chờ bấm ✅", "chay": "bot đang làm trên Nhanh", "xem": "đã điền form xem trước", "luu": "đã Lưu, chờ Nhanh cộng tồn",
          "xong": "xong", "huy": "đã huỷ", "loi": "lỗi"}


# ======================= thẻ xác nhận =======================
def _the(v, them=None):
    import khung as KH
    ngoai = [p for p in v.get("sp_goc") or [] if _sku(p.get("ma")) != v["sku"]]
    viec = [f"Mở trang tạo đơn trả của đơn gốc (ID Nhanh {v['id_goc']}) — Khách trả lại hàng, {KHO_TEN}",
            f"Món trả về: {KH.ten_sku(v['sku'])} ({v['sku']}) × {v['sl']}",
            f"Nhãn \"{NHAN}\", tick \"Tự vận chuyển\", chiết khấu 100%"]
    viec += (["(F9) Lưu → đổi trạng thái Thành công → Nhanh cộng tồn", "Nhanh có phiếu nhập trả → bot đóng ticket"] if bat()
             else ["Chụp màn hình gửi nhóm — CHƯA bấm Lưu (chế độ xem trước)", "Kho xem đúng thì bấm (F9) Lưu + đổi Thành công trên Nhanh"])
    L = [KH.the("Tạo đơn về đổi trên Nhanh", f"{v['ma_san'] or v['ma']} · ID Nhanh {v['id_goc']}"
                + (f" · ticket {v['tid']}" if v.get("tid") else ""),
                f"Khách trả {KH.ten_sku(v['sku'])} × {v['sl']} về kho — cần đơn \"Khách trả lại hàng\" để Nhanh cộng tồn",
                viec, "Bot (kho / chủ shop bấm ✅)", icon="📥")]
    for g in v.get("ghi") or []:
        L.append(f"🔁 Bot tự sửa: {esc(g)}")
    if ngoai:
        L.append("⚠️ Đơn gốc còn món khác: " + ", ".join(f"{esc(p.get('ma'))}×{p.get('sl')}" for p in ngoai)
                 + " — bot sẽ bỏ khỏi đơn về; không bỏ được thì dừng, không Lưu.")
    L.append("💾 <b>Chế độ THẬT</b>: bot sẽ Lưu trên Nhanh." if bat()
             else "🔎 <b>Chế độ XEM TRƯỚC</b>: bot chỉ điền form + chụp màn hình, không Lưu (chủ shop chưa bật).")
    if them:
        L.append(them)
    return "\n".join(L)


def _nut(v):
    return [[{"text": "✅ Làm", "callback_data": f"dv:ok:{v['id']}"}, {"text": "❌ Huỷ", "callback_data": f"dv:huy:{v['id']}"}]]


def tao_viec(chat, reply_to, ma, sku, sl, nguoi, r=None):
    o, ly = kiem(ma, sku, sl, r)
    if ly:
        import khung as KH
        return tsend(chat, KH.the("Chưa tạo đơn về được", ma, re.sub(r"<[^>]+>", "", ly), None, None, icon="⛔"), reply_to=reply_to)
    st = st_doc()
    vid = "DV-" + now().strftime("%d%m%H%M") + f"-{len(st) + 1}"
    v = {"id": vid, "ma": ma, "ma_san": o["ma_san"], "id_goc": o["id"], "sku": o["_sku"], "sl": int(sl), "ghi": o["_ghi"], "id_di": o["_di"],
         "sp_goc": o.get("sp") or [], "tid": (r or {}).get("ID", ""), "chat": chat, "nguoi": nguoi,
         "luc": now().strftime("%Y-%m-%d %H:%M"), "tt": "cho"}
    st[vid] = v
    m = tsend(chat, _the(v), _nut(v), reply_to=reply_to)
    v["mid"] = m   # message_id (int) hoặc None
    st_ghi(st)
    return m


def tu_ticket(r, chat, mid, who):
    """Nút trên ticket DHS ở bước Chờ nhập kho QLBH."""
    return tao_viec(chat, mid, r.get("Mã đơn"), r.get("SKU khách đang cầm"), 1, who, r)


def cmd(m, arg):
    chat, mid, who = m["chat"]["id"], m["message_id"], ten(m.get("from"))
    a = arg.split()
    if a and a[0].lower() in ("bat", "tat"):
        if str((m.get("from") or {}).get("id")) not in {str(x) for x in TK.duyet_ids()} | {str(TK.E.get("OWNER_TELE_ID") or "")}:
            return tsend(chat, "Chỉ chủ shop bật / tắt được chế độ Lưu thật.", reply_to=mid)
        if a[0].lower() == "bat":
            os.makedirs(os.path.dirname(BAT_F), exist_ok=True)
            open(BAT_F, "w").write(f"{who} {now():%Y-%m-%d %H:%M}\n")
            return tsend(chat, "💾 Đã BẬT: từ giờ bot tạo đơn về đổi sẽ <b>Lưu thật</b> trên Nhanh + đổi Thành công.", reply_to=mid)
        if os.path.exists(BAT_F):
            os.remove(BAT_F)
        return tsend(chat, "🔎 Đã TẮT: bot chỉ điền form + chụp màn hình, không Lưu.", reply_to=mid)
    if len(a) < 2:
        return tsend(chat, "📥 <b>Tạo đơn về đổi trên Nhanh</b>\n<code>/dondoi_ve mã-đơn-gốc SKU-khách-trả [SL]</code>\n"
                           "VD: <code>/dondoi_ve 261116EH0UXTJK JS-G3-ORLYMBIT-XL 1</code>\n"
                           f"Chế độ hiện tại: {'💾 Lưu thật' if bat() else '🔎 xem trước (không Lưu)'}", reply_to=mid)
    sl = int(a[2]) if len(a) > 2 and a[2].isdigit() else 1
    r = None
    try:
        r = next((x for x in TK.all_rows() if x.get("Loại") in (TK.LOAI["doi"][1],) and str(x.get("Mã đơn") or "").lower()
                  == a[0].lower() and x.get("Trạng thái") not in TK.DONG), None)
    except Exception:
        pass
    return tao_viec(chat, mid, a[0], a[1], sl, who, r)


def on_cb(cq, p):
    a, vid = p[1], p[2] if len(p) > 2 else ""
    st = st_doc()
    v = st.get(vid)
    c, mid, who = cq["message"]["chat"]["id"], cq["message"]["message_id"], ten(cq.get("from"))
    if not v or v.get("tt") != "cho":
        return answer(cq, "Thẻ này đã xử lý.", True)
    if a == "huy":
        v.update(tt="huy", ai=who); st_ghi(st); answer(cq, "Đã huỷ")
        return tedit(c, mid, _the(v, f"❌ {esc(who)} huỷ."))
    if a != "ok":
        return answer(cq)
    v.update(tt="chay", ai=who, bam=now().strftime("%Y-%m-%d %H:%M"), luu_that=bat()); st_ghi(st)
    answer(cq, "Bot đang mở Nhanh…")
    tedit(c, mid, _the(v, f"⏳ {esc(who)} bấm ✅ — bot đang làm trên Nhanh (1–3 phút), xong gửi ảnh vào đây."))
    CHAY(vid)


def _chay_nen(vid):
    """Chạy Chrome ở tiến trình riêng (không chặn bot nghe tin)."""
    import subprocess
    py = os.path.join(ROOT, ".venv", "bin", "python")
    subprocess.Popen([py if os.path.exists(py) else sys.executable, os.path.abspath(__file__), "chay", vid], cwd=ROOT,
                     stdout=open(os.path.join(ROOT, "logs", "don_ve.out"), "a"), stderr=subprocess.STDOUT, start_new_session=True)


CHAY = _chay_nen   # sân thử thay bằng hàm giả (không mở Chrome)


# ======================= bấm trên Nhanh (Playwright, hồ sơ Chrome của nhanh.py) =======================
class Dung(Exception):
    """Dừng có chủ ý ở 1 bước (chưa Lưu)."""


def _txt(page):
    try:
        return page.inner_text("body")
    except Exception:
        return ""


def _cho(page, ms=1500):
    page.wait_for_timeout(ms)


def _bam_ra_ngoai(page):
    """17/12: danh sách Nhãn mở che trang → click thường vào ô Ghi chú CSKH chờ 30s rồi lỗi. Bấm theo toạ độ (không chờ
    'clickable'), dự phòng bấm góc trống trên cùng."""
    gc = page.locator("textarea[placeholder='Ghi chú CSKH (Nội bộ)']").first
    try:
        gc.click(timeout=4000)
    except Exception:
        b = gc.bounding_box() if gc.count() else None
        if b:
            page.mouse.click(b["x"] + 20, b["y"] + 20)
        else:
            page.mouse.click(5, 5)
    _cho(page, 600)


def _chon_trong_list(page, o_mo, chu):
    """Ô chọn kiểu Nhanh (fakeDSelect): bấm mở → ô tìm trong .dropOptions (nếu có) → bấm mục đúng chữ."""
    o_mo.click(); _cho(page, 800)
    hop = page.locator(".dropOptions:visible").last
    try:
        tim = hop.locator("xpath=..").locator("input:visible").first
        if tim.count():
            tim.fill(chu); _cho(page, 1000)
    except Exception:
        pass
    page.locator(".dropOptions:visible .item", has=page.get_by_text(chu, exact=True)).first.click(); _cho(page, 800)


def _gia_tri(page, ph):
    """Giá trị ô input theo placeholder (dò trên trang thật 30/11/2026)."""
    o = page.locator(f"input[placeholder='{ph}']:visible, textarea[placeholder='{ph}']:visible")
    return (o.first.input_value() or "").strip() if o.count() else None


def dien_don(page, v, luu, log):
    """Làm y video. Ô/nút lấy từ trang thật nhanh.vn/order/manage/add2 (dò 30/11/2026). → ID đơn về (khi luu) hoặc ''."""
    url = f"https://nhanh.vn/order/manage/add2?businessId={NH.BIZ}&idReturn={v['id_goc']}"
    log(f"mở {url}")
    page.goto(url, wait_until="domcontentloaded")
    try:
        page.wait_for_selector("tr.productItem", timeout=20000)
    except Exception:
        pass
    _cho(page, 2000)
    if NH.het_phien(page):
        raise NH.CanDangNhap("Phiên Nhanh.vn hết hạn (Chrome của bot đang ở trang đăng nhập) — chủ shop gõ /dangnhapnhanh")
    gia_tri = page.evaluate("() => [...document.querySelectorAll('input')].map(i => i.value.trim())")
    if "Khách trả lại hàng" not in gia_tri:
        raise Dung("Nhanh không mở trang tạo đơn trả (ô loại đơn không phải \"Khách trả lại hàng\")")
    if _gia_tri(page, "ID Đơn / Mã vận đơn gốc") != str(v["id_goc"]):
        raise Dung(f"ô \"ID Đơn / Mã vận đơn gốc\" không phải {v['id_goc']}")
    log("✓ Khách trả lại hàng + ID đơn gốc")
    # kho (ô "Chọn kho hàng" — Nhanh điền sẵn theo đơn gốc)
    if KHO_TEN not in gia_tri:
        # Nhanh điền sẵn kho của đơn gốc (VD đơn Facebook bán ở KHO CỬA HÀNG PN) nhưng kiện về KHO TỔNG Q2 → đổi sang Q2 cho tồn
        # cộng đúng nơi có hàng (làm tay 02/12/2026 đơn về 896406215: bấm ô "Chọn kho hàng" → KHO TỔNG - CN QUẬN 2, món giữ nguyên)
        page.evaluate("""() => { const i = [...document.querySelectorAll('input')].find(x => x.offsetParent &&
            /^KHO /.test((x.value || '').trim())); if (i) i.setAttribute('data-kho-bot', '1'); }""")
        o_kho = page.locator("input[data-kho-bot='1']")
        if not o_kho.count():
            raise Dung(f"kho trên form không phải {KHO_TEN} và không thấy ô chọn kho để đổi")
        cu = o_kho.first.input_value()
        o_kho.first.click(); _cho(page, 800)
        page.locator(".dropOptions:visible .item", has_text=KHO_TEN).first.click(); _cho(page, 1500)
        gia_tri = page.evaluate("() => [...document.querySelectorAll('input')].map(i => i.value.trim())")
        if KHO_TEN not in gia_tri:
            raise Dung(f"không đổi được kho {cu} → {KHO_TEN}")
        log(f"✓ đổi kho {cu} → {KHO_TEN} (kiện về Q2)")
    log(f"✓ kho {KHO_TEN}")
    # món: tr.productItem — bỏ món khách không trả (≡ › Xóa), sửa SL
    def dong(s):
        return page.locator("tr.productItem", has_text=re.compile(re.escape(s), re.I))
    for p in v.get("sp_goc") or []:
        s = _sku(p.get("ma"))
        if not dong(s).count():
            if s == v["sku"]:
                raise Dung(f"form không có dòng {s}")
            continue
        if s != v["sku"]:
            dong(s).first.locator(".dropdown-toggle").last.click(); _cho(page, 600)
            dong(s).first.locator("li", has_text=re.compile(r"^\s*X[oó]a\s*$")).first.click(); _cho(page, 800)
            # 17/12: Nhanh hiện hộp "Bạn có chắc chắn muốn xóa?" → bấm nút Xóa trong hộp
            xn = page.locator(".modal:visible button, [role=dialog]:visible button", has_text=re.compile(r"X[oó]a")).first
            if xn.count():
                xn.click(); _cho(page, 1000)
            if dong(s).count():
                raise Dung(f"đơn gốc có thêm {s}, bot chưa bỏ được khỏi đơn về → kho làm tay")
            log(f"✓ bỏ {s} (khách không trả)")
            continue
        q = int(p.get("sl") or 1)
        if q != v["sl"]:
            # ô trong dòng: [chọn] [Ghi chú] [cân nặng] [giá] [SL] [%/$] [CK] → SL là ô text thứ 4 (sau Ghi chú, cân nặng, giá)
            o_text = [i for i in dong(s).first.locator("input[type=text]").all() if not i.get_attribute("placeholder")]
            if len(o_text) < 3 or (o_text[2].input_value() or "").strip() != str(q):
                raise Dung(f"không tìm đúng ô SL của {s} để sửa {q} → {v['sl']}")
            o_text[2].fill(str(v["sl"])); o_text[2].press("Tab"); _cho(page, 800)
        log(f"✓ món {s} × {v['sl']}")
    # nhãn
    _chon_trong_list(page, page.locator("input[placeholder='Nhãn']:visible").first, NHAN)
    _bam_ra_ngoai(page)   # bấm ra ngoài → đóng danh sách nhãn (Escape không đóng)
    if _gia_tri(page, "Nhãn") is not None and NHAN not in (_gia_tri(page, "Nhãn") or ""):
        raise Dung(f"chưa gắn được nhãn {NHAN}")
    log(f"✓ nhãn {NHAN}")
    # ghi chú CSKH (nội bộ) = mã đơn sàn (video: kho gõ mã đơn sàn vào đây)
    gc = page.locator("textarea[placeholder='Ghi chú CSKH (Nội bộ)']").first
    if gc.count() and not (gc.input_value() or "").strip():
        gc.fill(f"{v['ma_san'] or v['ma']} - đổi hàng (bot {v['id']})")
        log("✓ ghi chú CSKH: mã đơn sàn")
    # tự vận chuyển (trang thật tick sẵn; chưa tick thì tick)
    ck = page.evaluate("""() => { for (const c of document.querySelectorAll('input[type=checkbox]')) {
          let b = c; for (let i = 0; i < 4 && b; i++, b = b.parentElement)
            if ((b.innerText || '').trim().startsWith('Tự vận chuyển')) return c.checked ? 'co' : 'chua'; } return 'khong_thay'; }""")
    if ck == "chua":
        page.get_by_text("Tự vận chuyển", exact=True).first.click(); _cho(page, 800)
        ck = "co" if "co" == page.evaluate("""() => { for (const c of document.querySelectorAll('input[type=checkbox]')) {
          let b = c; for (let i = 0; i < 4 && b; i++, b = b.parentElement)
            if ((b.innerText || '').trim().startsWith('Tự vận chuyển')) return c.checked ? 'co' : 'chua'; } return ''; }""") else ck
    if ck != "co":
        raise Dung("chưa tick được \"Tự vận chuyển\"")
    log("✓ Tự vận chuyển")
    # chiết khấu 100% — ô "Chiết khấu" CUỐI trang (khung Thanh toán; ô đầu là cột chiết khấu của bảng sản phẩm)
    o_ck = page.locator("input[placeholder='Chiết khấu']:visible").last
    don_vi = o_ck.locator("xpath=following::select[1]")
    if don_vi.count() and don_vi.input_value() != "percent":
        don_vi.select_option("percent"); _cho(page, 500)
    o_ck.click(click_count=3); _cho(page, 300)   # ô này chỉ nhận phím gõ thật (fill/JS không ăn — thử trên trang thật 30/11)
    page.keyboard.press("Meta+A" if sys.platform == "darwin" else "Control+A")
    page.keyboard.type("100", delay=80); page.keyboard.press("Tab"); _cho(page, 1200)
    if (o_ck.input_value() or "").strip() != "100":
        raise Dung("chưa điền được chiết khấu 100%")
    tra = re.search(r"Trả khách:\s*([\d.]*)", _txt(page))
    if tra and tra.group(1).replace(".", "") not in ("", "0"):
        raise Dung(f"chiết khấu 100% mà Trả khách vẫn {tra.group(1)}")
    log("✓ chiết khấu 100%")
    # trạng thái Thành công (ô cuối trang, hướng dẫn của Nhanh: "đã nhận hàng → Thành công") → Nhanh cộng tồn
    o_tt = page.locator("select:has(option[value='60'])").last
    o_tt.select_option("60"); _cho(page, 800)
    if o_tt.input_value() != "60":
        raise Dung("chưa chọn được trạng thái Thành công")
    log("✓ trạng thái Thành công")
    try:
        page.locator("input[type=radio][value=aboutDetail]").check()
    except Exception:
        pass
    page.mouse.wheel(0, -5000); _cho(page, 500)
    if not luu:
        return ""
    # ---- LƯU (chỉ khi chủ shop đã bật) ----
    page.locator("button.btn-success", has_text="(F9) Lưu").first.click()
    for _ in range(25):
        _cho(page, 1000)
        if "/add2" not in page.url:
            break
    if "/add2" in page.url:
        raise Dung("bấm Lưu nhưng Nhanh chưa chuyển trang — xem ảnh, có thể báo thiếu ô nào đó (đơn CHƯA lưu)")
    _cho(page, 2000)
    m = re.search(r"[?&]id=(\d+)", page.url) or re.search(r"/(\d{8,11})(?:\D|$)", page.url)
    id_ve = m.group(1) if m and m.group(1) != str(v["id_goc"]) else ""
    log(f"✓ đã Lưu, đơn về {id_ve or '(chưa đọc được ID)'}")
    return id_ve


def doi_thanh_cong(page, id_ve, log):
    page.goto(f"https://nhanh.vn/order/manage/index?businessId={NH.BIZ}", wait_until="domcontentloaded"); _cho(page, 4000)
    page.get_by_placeholder("ID", exact=True).first.fill(str(id_ve))
    page.get_by_role("button", name="Lọc").first.click(); _cho(page, 4000)
    hang = page.locator("tr", has_text=str(id_ve)).first
    if not hang.count():
        raise Dung(f"danh sách đơn không ra đơn {id_ve}")
    hang.locator("input[type=checkbox]").first.check(); _cho(page, 500)
    page.get_by_text("Thao tác", exact=True).first.click(); _cho(page, 800)
    page.get_by_text("Đổi trạng thái", exact=True).first.click(); _cho(page, 1500)
    hop = page.locator("[role=dialog], .modal").filter(has_text="Đổi trạng thái").last
    _chon_trong_list(page, hop.get_by_text("Trạng thái", exact=True).first, "Thành công")
    hop.get_by_role("button", name=re.compile("Đổi trạng thái")).first.click(); _cho(page, 4000)
    page.reload(wait_until="domcontentloaded"); _cho(page, 3000)
    if "Thành công" not in page.locator("tr", has_text=str(id_ve)).first.inner_text():
        raise Dung(f"đã bấm Đổi trạng thái nhưng đơn {id_ve} chưa thấy Thành công")
    log(f"✓ đơn {id_ve} → Thành công")


def lam(v, luu):
    """Mở Chrome ẩn hồ sơ riêng (khoá chung với nhanh.py), làm việc v. → dict kết quả."""
    import fcntl
    from playwright.sync_api import sync_playwright
    os.makedirs(ANH_D, exist_ok=True)
    kq = {"buoc": [], "anh": [], "id_ve": "", "loi": "", "luu": luu}
    log = lambda s: (kq["buoc"].append(s), print(v["id"], s, flush=True))  # noqa: E731
    os.makedirs(NH.CACHE, exist_ok=True)
    lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_viewport_size({"width": 1500, "height": 1000})

        def chup(ten_):
            f = os.path.join(ANH_D, f"{v['id']}-{ten_}.png")
            try:
                page.screenshot(path=f, full_page=True); kq["anh"].append(f)
            except Exception:
                pass
        try:
            kq["id_ve"] = dien_don(page, v, luu, log)
            chup("form" if not luu else "da-luu")
            if luu and kq["id_ve"] and "Thành công" not in _txt(page)[:6000]:
                doi_thanh_cong(page, kq["id_ve"], log)   # dự phòng: như video (Danh sách › Thao tác › Đổi trạng thái)
                chup("thanh-cong")
        except Exception as e:
            kq["loi"] = f"{type(e).__name__ if not isinstance(e, Dung) else 'Dừng'}: {e}"
            chup("loi")
    finally:
        for f in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                f()
            except Exception:
                pass
        fcntl.flock(lockf, fcntl.LOCK_UN); lockf.close()
    return kq


LAM = lam   # sân thử thay bằng hàm giả


def chay(vid):
    st = st_doc()
    v = st.get(vid)
    if not v or v.get("tt") != "chay":
        print("không có việc", vid); return
    luu = bool(v.get("luu_that")) and bat()
    try:
        kq = LAM(v, luu)
    except Exception as e:
        kq = {"buoc": [], "anh": [], "id_ve": "", "loi": f"{type(e).__name__}: {e}", "luu": luu}
    st = st_doc(); v = st[vid]
    v.update(kq={k: kq[k] for k in ("buoc", "id_ve", "loi")}, xong_luc=now().strftime("%Y-%m-%d %H:%M"))
    import khung as KH
    if kq["loi"]:
        v["tt"] = "loi" if not (luu and kq["id_ve"]) else "luu"
        da_luu = luu and any("đã Lưu" in b for b in kq["buoc"])
        t = KH.the("Bot chưa tạo xong đơn về", f"{v['ma_san'] or v['ma']} (việc {vid})", kq["loi"],
                   (["Đơn ĐÃ LƯU trên Nhanh — kho mở đơn về, đổi trạng thái Thành công tay"] if da_luu else
                    ["Đơn CHƯA lưu trên Nhanh", "Kho làm tay theo SOP mục B (knowledge/SOP_NHANH_HOAN_DOI.md)",
                     "Hoặc gõ lại /dondoi_ve sau khi sửa"]), "Kho", icon="⚠️",
                   them=["<i>Các bước bot đã làm:</i>"] + [esc(b) for b in kq["buoc"][-8:]])
    elif not luu:
        v["tt"] = "xem"
        t = KH.the("Đã điền đơn về đổi — XEM TRƯỚC", f"{v['ma_san'] or v['ma']} (việc {vid})",
                   "Bot đã điền form trên Nhanh như ảnh, CHƯA bấm Lưu (chế độ xem trước)",
                   ["Xem ảnh: đúng kho, đúng món, nhãn Đơn về_Đổi, Tự vận chuyển, chiết khấu 100%",
                    "Kho tự tạo lại trên Nhanh y như ảnh → (F9) Lưu → đổi trạng thái Thành công",
                    "Bot tự đóng ticket khi Nhanh có phiếu nhập trả",
                    "Ảnh đúng nhiều lần → chủ shop gõ /dondoi_ve bat để bot Lưu thật"], "Kho", icon="🔎")
    else:
        v["tt"] = "luu"
        v["id_ve"] = kq["id_ve"]
        v["dong_09"] = ghi_09(v)
        t = KH.the("Bot đã tạo đơn về đổi trên Nhanh", f"{v['ma_san'] or v['ma']} → đơn về {kq['id_ve']} (việc {vid})",
                   "Đã Lưu + đổi Thành công — Nhanh cộng tồn món khách trả",
                   ["Bot tự đóng ticket khi Nhanh có phiếu nhập trả (lần đồng bộ kế tiếp)"], "Bot", icon="✅")
    st_ghi(st)
    chat, mid = v["chat"], v.get("mid")
    try:
        tsend(chat, t, reply_to=mid)
        for f in kq["anh"][-2:]:
            TG.reply_photo(TG.mk(chat, mid) if mid else TG.mk(chat, 0), f, f"{vid} · {os.path.basename(f)}")
    except Exception as e:
        print("don_ve: gửi kết quả lỗi", e, flush=True)
    if v.get("tid"):
        try:
            r = TK.get(v["tid"])
            if r:
                TK.upd(r, {}, f"bot đơn về đổi {vid}: {TT_TEN.get(v['tt'])}" + (f" · đơn về {v.get('id_ve')}" if v.get("id_ve") else ""),
                       "bot")
        except Exception:
            pass


# ======================= ghi bảng 09 =======================
COT_09 = "Đơn về Nhanh"


def ghi_09(v, send=True):
    """Bot tạo xong đơn về → ghi cột "Đơn về Nhanh" ở (các) dòng bảng 09 của kiện đó, để ai mở sheet cũng thấy đơn nào
    đã có đơn về, ai tạo. Dòng khớp: MVĐ / Đơn Nhanh trùng đơn gốc, đơn đi đổi (kho hay ghi đơn đi) hoặc MVĐ hoàn của ticket."""
    keys = {str(v.get(k) or "").lower() for k in ("id_goc", "ma_san", "id_di", "ma")} - {""}
    o = NH.don_theo_ma(v["id_goc"]) or {}
    di = NH.don_theo_ma(v["id_di"]) if v.get("id_di") else {}
    keys |= {str(x.get("mvd") or "").lower() for x in (o, di or {})} - {""}
    if v.get("tid"):
        try:
            r = TK.get(v["tid"]) or {}
            keys |= {NH.chuan_ma(r.get("MVĐ hoàn về")), str(r.get("Mã đơn") or "").lower()} - {""}
        except Exception:
            pass
    gia_tri = f"{v.get('id_ve') or '?'} · bot {v['id']} · {now():%d/%m %H:%M} · từ đơn {v['id_goc']} · {v['sku']}×{v['sl']}"
    out = []
    try:
        if send:
            TK.setup()   # sheet thật chưa có cột "Đơn về Nhanh" → thêm (chỉ thêm cột, không đụng dữ liệu)
        for r in TG.rows(TK.HOAN, fresh=True):
            if r.get(COT_09):
                continue
            ma = {NH.chuan_ma(r.get("MVĐ")), str(r.get("MVĐ") or "").lower(), str(r.get("Đơn Nhanh") or "").lower()} - {""}
            if ma & keys:
                if send:   # đơn về đã Lưu + Thành công → dòng 09 xong: ghi HOÀN THÀNH ở cột TRẠNG THÁI (như lượt 13h)
                    TG.kho("update", table=TG.sname(TK.HOAN), id=r["_id"], fields={COT_09: gia_tri, "TRẠNG THÁI": "HOÀN THÀNH"})
                out.append(r.get("MVĐ"))
        TG._CACHE.pop(TG.sname(TK.HOAN), None)
    except Exception as e:
        print("don_ve: ghi bảng 09 lỗi", e, flush=True)
    return out


# ======================= theo dõi sau khi Lưu (gọi từ nhap_hoan.dong_bo) =======================
def theo_doi(N, send=False):
    """Việc đã Lưu: Nhanh có phiếu nhập trả → xong; quá TRE_PHUT phút chưa có → báo kho 1 lần."""
    st, out = st_doc(), []
    for v in st.values():
        if v.get("tt") != "luu":
            continue
        ok, ly = N.da_nhap(None, v["id_goc"])
        if ok:
            v["tt"] = "xong"; out.append(f"{v['id']}: Nhanh đã nhập trả ({ly}) → xong")
            continue
        try:
            phut = (now() - datetime.strptime(v.get("xong_luc") or v["luc"], "%Y-%m-%d %H:%M")).total_seconds() / 60
        except ValueError:
            phut = 0
        if phut >= TRE_PHUT and not v.get("da_bao"):
            import khung as KH
            t = KH.the("Đơn về đổi chưa cộng tồn", f"{v['ma_san'] or v['ma']} → đơn về {v.get('id_ve') or '?'} ({v['id']})",
                       f"Bot đã Lưu {int(phut)} phút mà Nhanh chưa có phiếu nhập trả ({ly})",
                       ["Mở đơn về trên Nhanh, xem trạng thái đã Thành công chưa", "Chưa → đổi trạng thái Thành công tay"],
                       "Kho", icon="⚠️")
            out.append(re.sub(r"<[^>]+>", "", t))
            if send:
                v["da_bao"] = now().strftime("%Y-%m-%d %H:%M")
                tsend(v["chat"], t, reply_to=v.get("mid"))
    if send and out:
        st_ghi(st)
    return out


TK.EXT_CMDS["/dondoi_ve"] = cmd
TK.EXT_NHOM["/dondoi_ve"] = ("CHAT_ID", "TICKET_CHAT_ID")
TK.EXT_CB["dv"] = on_cb

if __name__ == "__main__":
    import lark as Lk
    a = sys.argv[1:] or ["help"]
    if a[0] == "chay" and len(a) > 1:
        TK.init(Lk.load_env(), start_worker=False)
        TG.S["env"] = TG.S.get("env") or Lk.load_env()
        chay(a[1])
    elif a[0] == "xem":
        for v in st_doc().values():
            print(v["id"], v.get("ma_san") or v["ma"], v["sku"], v["sl"], TT_TEN.get(v.get("tt")), (v.get("kq") or {}).get("loi", ""))
    else:
        print(__doc__)
