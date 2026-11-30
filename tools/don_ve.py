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
  4. chọn "Xem chi tiết" → (F9) Lưu  → lấy ID đơn về
  5. Danh sách đơn hàng › lọc ID › tick › Thao tác › Đổi trạng thái › Thành công → Nhanh cộng tồn + tạo phiếu nhập trả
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
def _xau_09(o):
    """Kiện hoàn của đơn này ở bảng 09 bị ghi lỗi/tráo/thiếu?"""
    try:
        import nhap_hoan as NHH
        keys = {str(o.get(k) or "").lower() for k in ("id", "ma_san", "mvd")} - {""}
        for r in TG.rows(TK.HOAN):
            if keys & {str(r.get(k) or "").lower() for k in ("MVĐ", "Đơn Nhanh")} and NHH._xau(r):
                return r.get("Tình trạng")
    except Exception:
        pass
    return ""


def kiem(ma, sku, sl=1, r=None):
    """→ (đơn Nhanh, None) nếu được làm; (None, lý do) nếu không."""
    sku = _sku(sku)
    if not ma or not sku:
        return None, "thiếu mã đơn gốc hoặc SKU khách trả"
    if r is not None and str(r.get("Tình trạng hàng hoàn") or "") in TK.XAU:
        return None, f"kiện hoàn ghi <b>{esc(r.get('Tình trạng hàng hoàn'))}</b> → không tạo đơn về, xử lý khiếu nại (ticket HHV)"
    o = NH.don_theo_ma(ma)
    if not o:
        return None, (f"Nhanh chưa thấy đơn <b>{esc(ma)}</b> (dữ liệu Nhanh lúc {esc(NH.meta().get('dong_bo') or '?')}). "
                      "Đơn sàn chưa về Nhanh thì Tải đơn trước, hoặc gõ đúng mã đơn sàn / ID Nhanh")
    xau = _xau_09(o)
    if xau:
        return None, f"kiện hoàn của đơn này ghi <b>{esc(xau)}</b> ở bảng 09 → không tạo đơn về, xử lý khiếu nại (ticket HHV)"
    if o["ma_san"].upper().endswith("R") or o.get("st") in (71, 72, 74):
        return None, (f"đơn {esc(o['ma_san'] or o['id'])} là đơn trả / hàng sàn hoàn ({esc(o.get('st_ten') or o.get('st'))}) → "
                      "dùng \"Nhập hoàn kho\" trên Nhanh (SOP mục A), không dùng lệnh này")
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
    if sku not in co:
        return None, (f"đơn gốc không có <b>{esc(sku)}</b> (đơn có: {esc(', '.join(f'{k}×{v}' for k, v in co.items()) or 'trống')}). "
                      "Ghi SKU khách TRẢ VỀ (món cũ), không phải món đổi sang")
    if int(sl) > co[sku]:
        return None, f"đơn gốc chỉ có {co[sku]} cái {esc(sku)}, không trả {sl} được"
    for v in st_doc().values():
        if v.get("id_goc") == o["id"] and v.get("tt") not in ("huy", "loi"):
            return None, f"đơn này đã có việc {esc(v['id'])} ({esc(TT_TEN.get(v.get('tt'), v.get('tt')))}) — không tạo 2 lần"
    return o, None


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
    v = {"id": vid, "ma": ma, "ma_san": o["ma_san"], "id_goc": o["id"], "sku": _sku(sku), "sl": int(sl),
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


def _chon_trong_list(page, o_mo, chu):
    """Mở 1 ô chọn (o_mo = locator) → gõ tìm (nếu có ô tìm) → bấm đúng mục `chu`."""
    o_mo.click(); _cho(page, 800)
    tim = page.locator("input[type=search]:visible, input[placeholder*='Tìm']:visible").last
    try:
        if tim.count():
            tim.fill(chu); _cho(page, 1000)
    except Exception:
        pass
    page.get_by_text(chu, exact=True).last.click(); _cho(page, 800)


def dien_don(page, v, luu, log):
    """Làm y video. log(bước) ghi lại từng bước. Trả ID đơn về (khi luu) hoặc ''."""
    url = f"https://nhanh.vn/order/manage/add2?businessId={NH.BIZ}&idReturn={v['id_goc']}"
    log(f"mở {url}")
    page.goto(url, wait_until="domcontentloaded"); _cho(page, 5000)
    if "/login" in page.url:
        raise NH.CanDangNhap("Phiên Nhanh.vn hết hạn — chủ shop gõ /dangnhapnhanh")
    t = _txt(page)
    if "Khách trả lại hàng" not in t:
        raise Dung("Nhanh không mở trang tạo đơn trả (không thấy \"Khách trả lại hàng\")")
    if not page.evaluate("id => [...document.querySelectorAll('input')].some(i => i.value.trim() === id)", str(v["id_goc"])):
        raise Dung(f"ô ID đơn gốc không phải {v['id_goc']}")
    log("✓ Khách trả lại hàng + ID đơn gốc")
    # kho
    if KHO_TEN not in t:
        try:
            _chon_trong_list(page, page.get_by_text("Chọn kho hàng", exact=True).locator("xpath=.."), KHO_TEN)
        except Exception:
            pass
        if KHO_TEN not in _txt(page):
            raise Dung(f"chưa chọn được kho {KHO_TEN}")
    log(f"✓ kho {KHO_TEN}")
    # món: bỏ món khách không trả, sửa SL
    for p in v.get("sp_goc") or []:
        s = _sku(p.get("ma"))
        hang = page.locator("tr", has_text=re.compile(re.escape(s), re.I)).first
        if not hang.count():
            if s == v["sku"]:
                raise Dung(f"form không có dòng {s}")
            continue
        if s != v["sku"]:
            try:   # menu ≡ cuối dòng → Xoá
                hang.locator("button, [class*=menu], [class*=dropdown]").last.click(); _cho(page, 600)
                page.get_by_text(re.compile(r"^(Xóa|Xoá)")).last.click(); _cho(page, 800)
            except Exception:
                pass
            if page.locator("tr", has_text=re.compile(re.escape(s), re.I)).count():
                raise Dung(f"đơn gốc có thêm {s}, bot chưa bỏ được khỏi đơn về → kho làm tay")
            log(f"✓ bỏ {s} (khách không trả)")
            continue
        q = int(p.get("sl") or 1)
        if q != v["sl"]:
            o_sl = [i for i in hang.locator("input").all() if (i.input_value() or "").strip() == str(q)]
            if len(o_sl) != 1:
                raise Dung(f"không tìm được ô SL của {s} để sửa {q} → {v['sl']}")
            o_sl[0].fill(str(v["sl"])); o_sl[0].press("Tab"); _cho(page, 800)
        log(f"✓ món {s} × {v['sl']}")
    # nhãn
    _chon_trong_list(page, page.get_by_text("Nhãn", exact=True).last, NHAN)
    page.keyboard.press("Escape"); _cho(page, 500)
    if NHAN not in _txt(page):
        raise Dung(f"chưa gắn được nhãn {NHAN}")
    log(f"✓ nhãn {NHAN}")
    # ghi chú = mã đơn sàn (ô ghi chú nội bộ, không phải "Ghi chú khách hàng (Để in)")
    try:
        gc = [x for x in page.locator("textarea:visible").all() if "Để in" not in (x.get_attribute("placeholder") or "")]
        if gc and not (gc[0].input_value() or "").strip():
            gc[0].fill(f"{v['ma_san'] or v['ma']} - đổi hàng (bot {v['id']})"); log("✓ ghi chú mã đơn sàn")
    except Exception:
        log("· bỏ qua ghi chú")
    # tự vận chuyển
    ck = page.get_by_label("Tự vận chuyển")
    try:
        if ck.count():
            ck.first.check()
        else:
            page.get_by_text("Tự vận chuyển", exact=True).first.click()
    except Exception:
        page.get_by_text("Tự vận chuyển", exact=True).first.click()
    _cho(page, 800)
    if not page.evaluate("""() => { const l = [...document.querySelectorAll('label, span, div')].find(e =>
          e.childElementCount < 3 && e.textContent.trim() === 'Tự vận chuyển');
        if (!l) return false; let b = l; for (let i = 0; i < 4 && b; i++, b = b.parentElement) {
          const c = b.querySelector('input[type=checkbox]'); if (c) return c.checked; } return false; }"""):
        raise Dung("chưa tick được \"Tự vận chuyển\"")
    log("✓ tick Tự vận chuyển")
    # chiết khấu 100% (ô đầu khung Thanh toán, đơn vị %)
    the_tt = page.locator("div", has=page.get_by_text("Thanh toán", exact=True)).filter(
        has=page.get_by_placeholder("Tiền đặt cọc")).last
    if not the_tt.count():
        raise Dung("không thấy khung Thanh toán")
    if "%" not in the_tt.inner_text():
        raise Dung("ô chiết khấu không ở đơn vị %")
    o_ck = the_tt.locator("input:visible").first
    o_ck.fill("100"); o_ck.press("Tab"); _cho(page, 1000)
    log("✓ chiết khấu 100%")
    try:
        page.get_by_text("Xem chi tiết", exact=True).last.click()
    except Exception:
        pass
    if not luu:
        return ""
    # ---- LƯU (chỉ khi chủ shop đã bật) ----
    page.get_by_role("button", name=re.compile(r"\(F9\)\s*Lưu")).first.click()
    for _ in range(20):
        _cho(page, 1000)
        if "/add2" not in page.url:
            break
    if "/add2" in page.url:
        raise Dung("bấm Lưu nhưng Nhanh chưa chuyển trang — xem ảnh, có thể báo thiếu ô nào đó (đơn CHƯA lưu)")
    m = re.search(r"[?&/](?:id=)?(\d{9,10})(?:\D|$)", page.url) or re.search(r"\b(\d{9,10})\b", _txt(page)[:3000])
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
            if luu and kq["id_ve"]:
                doi_thanh_cong(page, kq["id_ve"], log)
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
