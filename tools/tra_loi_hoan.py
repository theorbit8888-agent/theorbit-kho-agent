"""Kho TRẢ LỜI thẻ /hoan của bot bằng chữ ("Đơn về ARCHIVE-L, áo nguyên vẹn") → bot tự ghi bảng 09, không gọi Claude.

Trước 03/12/2026 tin kiểu này rơi sang Claude trên máy chủ và lỗi ("⚠️ Bot kho chưa xử lý được tin này"), kho phải ghi tay
vào Ghi chú → lượt 13h không đọc được món, kiện đổi -001 đơn gốc nhiều món phải làm tay.

Bot hiểu:
  • MÓN TRONG KIỆN: mã SKU đầy đủ (JS-E3-07-XL) hoặc viết tắt mẫu-size (ARCHIVE-L, 23-M, 07-XL), nhiều món cách dấu phẩy,
    "x2" = 2 cái. Viết tắt khớp nhiều mã → ưu tiên mã trong đơn của kiện; vẫn nhiều → hỏi lại, KHÔNG đoán.
    Ghi cột "Sản phẩm" = "Tên (SKU) x1 ‖ kho ghi <giờ> <người> · …" → lượt 13h nhập hoàn đúng món; kiện đổi -001 tạo đơn
    về đúng món kho ghi (hoan_tu_dong.doi_hang).
  • TÌNH TRẠNG (nguyên vẹn / lỗi-bẩn / tráo / thiếu): khác cái đã bấm → gửi lại 4 nút để kho bấm xác nhận (bấm nút mới mở
    ticket, hỏi ảnh/video như cũ). Cùng cái đã bấm → chỉ ghi nhận.
  • Kiện đã nhập Nhanh (bảng 09 có Nhập hoàn / Đơn về / kho ghi HOÀN THÀNH) → không sửa, báo kho sửa tay trên Nhanh.
  • Không hiểu gì → chỉ mẫu câu, không im lặng.
Chỉ nhận tin TRẢ LỜI tin của bot trong nhóm Kho mà tin đó (hoặc tin trả lời) có MVĐ của 1 kiện 09 nhận trong 7 ngày.
"""
import re
import unicodedata
from datetime import datetime, timedelta

import ticket as TK
import orbit_tg as TG
import nhanh as NH

esc = TK.esc
SIZE = {"XS", "S", "M", "L", "XL", "XXL", "2XL", "3XL", "FREESIZE", "FREE"}
NGAY_XEM = 7


def _bo_dau(t):
    t = unicodedata.normalize("NFD", str(t or "").replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def _ma(text):
    """Các mã dài (MVĐ / mã đơn) trong 1 tin."""
    return [x for x in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]{5,}", str(text or "")) if re.search(r"\d{5,}", x)]


def _rows():
    tu = (datetime.now() - timedelta(days=NGAY_XEM)).strftime("%Y-%m-%d")
    return [r for r in TG.rows(TK.HOAN) if r.get("Người nhận") and str(r.get("Ngày") or "")[:10] >= tu and r.get("MVĐ")]


def kien(m):
    """Tin m trả lời thẻ bot → dòng 09 của kiện (hoặc None). Ưu tiên MVĐ gõ trong tin, rồi MVĐ trong tin bot."""
    par = m.get("reply_to_message") or {}
    by = {}
    for r in _rows():
        by.setdefault(str(r["MVĐ"]).upper(), r)
    for src in ((m.get("text") or m.get("caption") or ""), (par.get("text") or par.get("caption") or "")):
        hit = {by[x.upper()]["_id"]: by[x.upper()] for x in _ma(src) if x.upper() in by}
        if len(hit) == 1:
            return next(iter(hit.values()))
        if len(hit) > 1:
            return None   # tin bot có nhiều kiện (VD "Đã ghi 5 kiện") → kho phải gõ MVĐ trong câu trả lời
    return None


def nhan(m):
    """Gọi từ ticket.on_update: tin này để module này xử lý?"""
    try:
        chat = str(m["chat"]["id"])
        par = m.get("reply_to_message") or {}
        t = (m.get("text") or m.get("caption") or "").strip()
        if chat != str(TK.E.get("CHAT_ID", "")) or not (par.get("from") or {}).get("is_bot") or not t or t.startswith("/"):
            return False
        if m.get("photo") or m.get("video") or m.get("document"):
            return False
        return kien(m) is not None
    except Exception as e:
        print("tra_loi_hoan: lỗi kiểm tin", repr(e)[:150], flush=True)
        return False


# ---------------- đọc câu kho ----------------
def tinh_trang(text):
    s, t = _bo_dau(text), str(text or "").lower()
    if re.search(r"\bkhong (con )?nguyen ven\b|\bloi\b|\bhong\b|\brach\b|\bda mac\b|\bmat tag\b|\bdo ban\b", s) \
            or re.search(r"bẩn|hôi|ố vàng", t):
        return TK.XAU[0]
    if re.search(r"\btrao\b", s):
        return TK.XAU[1]
    if re.search(r"\bthieu\b", s):
        return TK.XAU[2]
    if re.search(r"\bnguyen ven\b", s):
        return TK.TINH_TRANG[0]
    return ""


def _token(text, mvd):
    """[(token, SL)] dạng MẪU-SIZE / SKU trong câu kho (bỏ MVĐ, mã đơn)."""
    out = []
    bo = {x.upper() for x in _ma(text)} | {str(mvd).upper()}
    for mo in re.finditer(r"[A-Za-z0-9]+(?:[-–][A-Za-z0-9]+)+(?:\s*[xX×]\s*(\d+))?", str(text or "")):
        tok = re.sub(r"\s*[xX×]\s*\d+$", "", mo.group(0)).replace("–", "-").upper()
        if tok in bo or re.fullmatch(r"[\d\-]+", tok):
            continue
        p = tok.split("-")
        if p[-1] not in SIZE and tok not in NH.products():
            continue
        out.append((tok, int(mo.group(1) or 1)))
    return out


def _sku_don(r):
    """SKU của các đơn liên quan kiện (đơn đi / đơn gốc đổi / "Đơn gốc gồm" trong cột Sản phẩm) — để ưu tiên khi viết tắt."""
    s = set(re.findall(r"\(([A-Z0-9][A-Z0-9\-]+)\)", str(r.get("Sản phẩm") or "")))
    s |= set(re.findall(r"\b([A-Z]{2}-[A-Z0-9]+-[A-Z0-9\-]+)\s*x\d+", str(r.get("Sản phẩm") or "")))
    for ma in (r.get("Đơn Nhanh"), r.get("MVĐ")):
        o = NH.don_theo_ma(ma) if ma else None
        if not o:
            continue
        s |= {str(p.get("ma") or "").upper() for p in (o.get("sp") or []) + (o.get("qua") or [])}
        if o.get("goc_doi"):
            g = NH.don_theo_ma(o["goc_doi"])
            s |= {str(p.get("ma") or "").upper() for p in (g or {}).get("sp") or []}
        break
    return s - {""}


def tim_sku(tok, uu_tien=()):
    """'ARCHIVE-L' → ['TS-A1-ARCHIVE-L']. Khớp nhiều → lọc theo đơn của kiện; vẫn nhiều thì trả cả danh sách."""
    P = {k.upper(): k for k in NH.products()}
    t = tok.upper()
    if t in P:
        return [P[t]]
    c = [P[k] for k in P if k.endswith("-" + t)]
    if not c:
        p = t.split("-")
        c = [P[k] for k in P if k.endswith("-" + p[-1]) and all(x in k.split("-") for x in p[:-1])]
    u = {x.upper() for x in uu_tien}
    if len(c) > 1 and u:
        c2 = [k for k in c if k.upper() in u]
        c = c2 or c
    return sorted(set(c))


def _ten(sku):
    t = (NH.products().get(sku) or NH.products().get(str(sku).upper()) or {}).get("ten")
    return f"{t} ({sku})" if t else f"({sku})"


def _da_nhap(r):
    import nhap_hoan as NHH
    if r.get("Nhập hoàn Nhanh") or r.get("Đơn về Nhanh"):
        return "bảng 09 đã ghi " + ("Nhập hoàn Nhanh" if r.get("Nhập hoàn Nhanh") else "Đơn về Nhanh")
    tt = NHH.tt_tay(r)
    return f"kho đã ghi {tt}" if tt else ""


# ---------------- xử lý ----------------
def xu_ly(m):
    chat, u = m["chat"]["id"], m.get("from") or {}
    who = TK.ten(u)
    text = (m.get("text") or m.get("caption") or "").strip()
    TG._CACHE.pop(TG.sname(TK.HOAN), None)
    r = kien(m)
    if not r:
        return
    mvd = str(r.get("MVĐ"))
    rep = lambda s, b=None: TK.tsend(chat, s, b, reply_to=m["message_id"])  # noqa: E731
    toks = _token(text, mvd)
    tt = tinh_trang(text)
    if not toks and not tt:
        return rep(f"🤔 Bot chưa hiểu tin cho kiện <code>{esc(mvd)}</code>. Trả lời thẻ theo mẫu:\n"
                   "• <code>đơn về ARCHIVE-L</code> (món trong kiện, mẫu-size hoặc mã SKU; nhiều món cách dấu phẩy, x2 = 2 cái)\n"
                   "• <code>nguyên vẹn</code> / <code>lỗi</code> / <code>tráo</code> / <code>thiếu</code>\n"
                   "Có thể gộp: <code>đơn về 07-XL, nguyên vẹn</code>")
    da = _da_nhap(r)
    dong, hoi, ghi = [], [], {}
    if toks:
        if da:
            dong.append(f"⛔ Kiện đã nhập Nhanh ({esc(da)}) → bot KHÔNG sửa món; sai thì kho sửa tay trên Nhanh.")
        else:
            uu = _sku_don(r)
            mon = []
            for tok, sl in toks:
                c = tim_sku(tok, uu)
                if len(c) == 1:
                    mon.append((c[0], sl))
                elif not c:
                    hoi.append(f"<code>{esc(tok)}</code>: Nhanh không có mã nào như vậy")
                else:
                    hoi.append(f"<code>{esc(tok)}</code> khớp nhiều mã: " + ", ".join(f"<code>{esc(x)}</code>" for x in c[:6]))
            if mon and not hoi:
                cu = str(r.get("Sản phẩm") or "")
                truoc, _, sau = cu.partition("‖")
                goc = re.sub(r"^\s*Đơn gốc gồm:\s*", "", sau.strip()) if "Đơn gốc gồm" in sau else ""
                moi = "; ".join(f"{_ten(s)} x{n}" for s, n in mon)
                ghi["Sản phẩm"] = (moi + f" ‖ kho ghi {datetime.now().strftime('%d/%m %H:%M')} {who}"
                                   + (f" · Đơn gốc gồm: {goc}" if goc else "")
                                   + (f" · bot đọc trước: {truoc.strip()}" if truoc.strip() and truoc.strip() != moi else ""))
                dong.append(f"📦 Trong kiện: <b>{esc(moi)}</b>")
                ngoai = [s for s, _ in mon if uu and s.upper() not in {x.upper() for x in uu}]
                if ngoai:
                    dong.append(f"⚠️ {', '.join(esc(x) for x in ngoai)} không có trong đơn của kiện → 13h bot không nhập "
                                "(sai món/size, kho tự xử lý).")
                elif str(mvd).endswith("-001") or (NH.don_theo_ma(r.get("Đơn Nhanh")) or {}).get("goc_doi"):
                    dong.append("→ 13h bot tạo đơn về đổi đúng món này" + ("." if uu else " (đơn gốc đúng món đó)."))
                elif uu:
                    dong.append("→ 13h bot nhập hoàn đúng món này.")
                else:
                    dong.append("→ Bot chưa thấy đơn của kiện để đối chiếu; 13h bot tra đơn, đúng món thì nhập hoàn, "
                                "sai món/size thì để kho làm.")
    if ghi or text:
        old = str(r.get("Ghi chú") or "")
        ghi["Ghi chú"] = (old + " · " if old else "") + f"{datetime.now().strftime('%H:%M')} {who}: {text}"[:300]
        TG.kho("update", table=TG.sname(TK.HOAN), id=r["_id"], fields=ghi)
        TG._CACHE.pop(TG.sname(TK.HOAN), None)
    nut = None
    if tt:
        if tt == r.get("Tình trạng"):
            dong.append(f"Tình trạng: {esc(tt)} (đúng như đã bấm).")
        elif da:
            dong.append(f"⛔ Kho ghi <b>{esc(tt)}</b> nhưng kiện đã nhập Nhanh với {esc(r.get('Tình trạng') or '—')} → sửa tay trên Nhanh.")
        else:
            dong.append(f"❓ Đang ghi <b>{esc(r.get('Tình trạng') or 'chưa chọn')}</b>, tin này ghi <b>{esc(tt)}</b> → "
                        "bấm lại đúng tình trạng bên dưới (bấm mới đổi, kiện xấu bot hỏi ảnh/video như cũ).")
            nut = [[{"text": t, "callback_data": f"tk:h:{r['_id']}:{k}"}] for k, t in enumerate(TK.TINH_TRANG)]
    if hoi:
        dong.append("❓ Chưa ghi món — " + "; ".join(hoi)
                    + ". Trả lời lại thẻ với mã SKU đầy đủ (VD <code>đơn về TS-A1-ARCHIVE-L</code>).")
    rep(f"{'✅' if ghi.get('Sản phẩm') else '📝'} Kiện <code>{esc(mvd)}</code> — {esc(who)}\n" + "\n".join(dong), nut)


TK.EXT_BOT_REPLY.append((nhan, xu_ly))
