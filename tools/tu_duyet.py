#!/usr/bin/env python3
"""BOT TỰ ĐỒNG Ý HOÀN TRÊN SÀN khi kho ghi kiện NGUYÊN VẸN (chủ shop chốt 09/12/2026: "duyệt hàng hoàn nguyên vẹn thì đồng ý
luôn sau khi mình oke" — mình oke = kho bấm ✅ Nguyên vẹn ở thẻ /hoan).

Kho quét /hoan 1 kiện → bấm ✅ Nguyên vẹn. Bot chỉ tự bấm khi ĐỦ cả 4:
  1. đối chiếu sàn KHỚP (có yêu cầu trả hàng trên sàn của đúng kiện này),
  2. bot đọc được món khách trả và món đó khớp đơn gốc (không "chưa ghép" / "chưa rõ món"),
  3. sàn đang ở bước shop xác nhận hàng trả về:
       TikTok  "Chấp nhận bưu kiện trả hàng"  (dòng có cả nút Kháng nghị — sàn đã hoàn tiền nhanh cho khách)
       Shopee  "Nhận hàng trong tình trạng tốt" (Shopee đã hoàn tiền) hoặc "Hoàn Tiền" (Chờ bạn xác nhận hàng trả về)
  4. kho bấm ✅ Nguyên vẹn ở thẻ /hoan 1 kiện (quét nhiều tem 1 lần = "mặc định nguyên vẹn" chưa ai mở kiện → KHÔNG tự bấm).
Đơn có NHIỀU yêu cầu trả hàng trên sàn (nhiều thẻ cùng mã đơn) → bot không bấm (không biết kiện ứng với yêu cầu nào).
Thiếu 1 điều → như cũ: bot nhắc kho vào sàn bấm tay + nút ✅ Đã duyệt hoàn trên sàn.
Kiện lỗi / tráo / thiếu / sai món: KHÔNG bao giờ tự đồng ý (đi luồng khiếu nại như cũ). TikTok còn "Phản hồi" (chờ phê duyệt
yêu cầu) là việc CSKH, bot không bấm.

Bấm xong bot mở lại trang kiểm nút đã mất mới báo ✅, ghi bảng 09 "Sàn: kho đã duyệt trên sàn … Bot" → tắt nhắc 2h.
Không thấy nút / sàn hỏi thêm thông tin / lỗi → bot báo lại thẻ kèm ảnh + nút để kho bấm tay.

CÔNG TẮC: mặc định XEM TRƯỚC — bot tìm đúng nút của đơn trên sàn, khoanh đỏ, chụp màn hình gửi nhóm, KHÔNG bấm (kho vẫn bấm tay).
Chủ shop xem vài lần đúng thì gõ "/tuduyet bat" để bot bấm thật; "/tuduyet tat" để tắt. File logs/tu_duyet_bat.
Chrome: hồ sơ riêng của bot (đăng nhập sàn 1 lần bằng /dangnhapsan, dùng chung với khiếu nại).

  python3 tools/tu_duyet.py chay TEM     # (bot tự gọi khi kho bấm Nguyên vẹn) mở sàn, tìm nút, bấm (nếu đã bật)
  python3 tools/tu_duyet.py xem          # in sổ
"""
import json, os, sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orbit_tg as TG  # noqa: E402
import ticket as TK  # noqa: E402
import nhanh as NH  # noqa: E402

ROOT = TK.ROOT
STATE_F = os.path.join(ROOT, "logs", "tu_duyet.json")
BAT_F = os.path.join(ROOT, "logs", "tu_duyet_bat")
ANH_D = os.path.join(ROOT, "logs", "tu_duyet")
SP_URL = "https://banhang.shopee.vn/portal/sale/returnrefundcancel"
TT_URL = "https://seller-vn.tiktok.com/order/return?tab=800"
TEN = {"shopee": "Shopee", "tiktok": "TikTok"}
# nút "đồng ý" theo sàn, ưu tiên trước → sau (dò trang thật 09/12/2026, chỉ đọc)
NUT = {"tiktok": ["Chấp nhận bưu kiện trả hàng"],
       "shopee": ["Nhận hàng trong tình trạng tốt", "Hoàn Tiền"]}
# trạng thái sổ đọc sàn (hoan_san) mà nút đồng ý có thể có
NUT_SAN = {"tiktok": {"khang_nghi"}, "shopee": {"xac_nhan", "kiem_hang"}}
NUT_XAC_NHAN = ("Xác nhận", "Chấp nhận", "Đồng ý", "Hoàn Tiền", "Hoàn tiền", "OK")
esc, tsend = TK.esc, TK.tsend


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
    json.dump(st, open(STATE_F + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(STATE_F + ".tmp", STATE_F)


class Dung(Exception):
    """Dừng có chủ ý (chưa bấm)."""


def du_dieu_kien(tem):
    """→ (dict việc, "") nếu bot được tự bấm, hoặc (None, lý do không tự bấm)."""
    import hoan_san
    k = hoan_san.doi_chieu(tem)
    if k.get("kq") != "khop":
        return None, {"lech": "món khách trả lệch đơn gốc", "xong": "đã xử lý trên sàn rồi"}.get(k.get("kq"), "")
    ma, e, o, sp, tra = hoan_san.tim_yc(tem)
    san = (e or {}).get("kenh") or tra.get("kenh") or ""
    if not e or san not in NUT:
        return None, "chưa thấy yêu cầu trên trang trả hàng của sàn"
    if tra.get("chua_ghep"):
        return None, "chưa rõ món khách trả là món nào"
    if not str(sp or "").strip():
        return None, "bot chưa đọc được món khách trả"
    if e.get("nut") not in NUT_SAN[san]:
        return None, {"phan_hoi": "sàn còn chờ shop phê duyệt yêu cầu (việc CSKH)",
                      "dang_tra": "sàn chưa ghi kiện về shop"}.get(e.get("nut"), "sàn chưa tới bước xác nhận hàng trả về")
    return {"tem": tem, "ma": ma, "san": san, "sp": str(sp).split(" ‖ ")[0][:140], "mvd": e.get("mvd", "")}, ""


def xin(tem, chat, mid, who):
    """Gọi khi kho bấm ✅ Nguyên vẹn ở thẻ /hoan 1 kiện. → (chữ thêm vào thẻ, nút) hoặc None (không tự bấm → luồng tay cũ)."""
    try:
        v, ly = du_dieu_kien(tem)
    except Exception as e:
        print("tu_duyet: xét điều kiện lỗi", repr(e)[:200], flush=True)
        return None
    if not v:
        if ly:
            print(f"tu_duyet: {tem} không tự bấm — {ly}", flush=True)
        return None
    st = st_doc()
    cu = st.get(tem) or {}
    if cu.get("tt") == "chay" or (cu.get("tt") == "xong" and cu.get("gui_that")):
        return None
    v.update(chat=str(chat), mid=mid, ai=who, luc=now().strftime("%Y-%m-%d %H:%M"), tt="chay", gui_that=bat())
    st[tem] = v
    st_ghi(st)
    CHAY(tem)
    if v["gui_that"]:
        return (f"\n🤖 Bot đang tự bấm <b>đồng ý</b> trên {TEN[v['san']]} (đơn <code>{esc(v['ma'])}</code>), xong báo ở đây — "
                "kho KHÔNG cần vào sàn.", None)
    return ("\n→ Vào sàn bấm <b>đồng ý hoàn / xác nhận nhận hàng</b>, xong bấm nút dưới.\n🔎 Bot đang tìm nút đồng ý của đơn "
            "này trên sàn để chụp ảnh (xem trước, bot CHƯA bấm).",
            [[{"text": "✅ Đã duyệt hoàn trên sàn", "callback_data": f"hs:d:{tem}"[:64]}]])


def _chay_nen(tem):
    import subprocess
    py = os.path.join(ROOT, ".venv", "bin", "python")
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    subprocess.Popen([py if os.path.exists(py) else sys.executable, os.path.abspath(__file__), "chay", tem], cwd=ROOT,
                     stdout=open(os.path.join(ROOT, "logs", "tu_duyet.out"), "a"), stderr=subprocess.STDOUT, start_new_session=True)


CHAY = _chay_nen   # sân thử thay bằng hàm giả


# ======================= trên sàn (Playwright, hồ sơ Chrome của bot) =======================
JS_NUT = r"""([ma, chus, lam]) => {
  // Nút của ĐÚNG đơn: lấy nút đầu tiên nằm SAU chữ mã đơn và TRƯỚC thẻ đơn kế tiếp (dò TikTok 02/12/2026: khung nhỏ nhất chứa
  // cả mã lẫn nút là cả danh sách → không dùng ancestor). Thẻ kế tiếp: dòng "ID đơn hàng" (TikTok) / "Mã đơn hàng" (Shopee).
  const la = x => x.childElementCount === 0;
  const hd = [...document.querySelectorAll('*')].filter(x => la(x) && /^(ID đơn hàng|Mã đơn hàng)/.test((x.textContent || '').trim()));
  // chữ mã đơn ĐANG HIỆN, đúng nguyên mã (Shopee còn 2 chỗ ẩn chứa mã: gợi ý "Tìm kiếm '…'" + ô tìm — dò 09/12/2026)
  const ds = [...document.querySelectorAll('*')].filter(x => la(x) && x.offsetParent && (x.textContent || '').trim() === ma);
  if (!ds.length) return {thay: false};
  // đơn có NHIỀU yêu cầu trả hàng = nhiều thẻ cùng mã (dò TikTok 09/12/2026: 1 đơn 3 thẻ) → bot không biết kiện này của yêu cầu nào
  if (ds.length > 1) return {thay: true, nut: '', nhieu: ds.length};
  const dau = ds[0];
  const sau = hd.find(h => h !== dau && (dau.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING)
                           && h.textContent.trim().length < 20);
  const trong = x => (dau.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING)
                     && (!sau || (x.compareDocumentPosition(sau) & Node.DOCUMENT_POSITION_FOLLOWING));
  const bs = [...document.querySelectorAll('button')].filter(x => x.offsetParent && trong(x));
  for (const chu of chus) {
    const b = bs.find(x => x.innerText.trim() === chu);
    if (!b) continue;
    b.scrollIntoView({block: 'center'});
    if (lam === 'bam') b.click(); else if (lam === 'khoanh') { b.style.outline = '4px solid red'; b.style.outlineOffset = '2px'; }
    return {thay: true, nut: chu};
  }
  return {thay: true, nut: '', co: bs.map(x => x.innerText.trim()).filter(Boolean).slice(0, 6)}; }"""


def _cho(page, ms=1200):
    page.wait_for_timeout(ms)


def _ra_dang_nhap(page, san):
    u = page.url.lower()
    if "login" in u or "signin" in u or page.locator("input[type=password]:visible").count():
        raise NH.CanDangNhap(f"Chrome của bot chưa đăng nhập {TEN[san]} Seller Center — chủ shop gõ /dangnhapsan")


def _bam_chu(page, chu):
    return page.evaluate("""(chu) => { const e = [...document.querySelectorAll('button, span, div')].filter(x =>
        x.offsetParent && x.textContent.trim() === chu).pop(); if (e) e.click(); return !!e; }""", chu)


def _mo_don(page, v):
    """Mở trang trả hàng của sàn tới chỗ thấy đơn v["ma"]. → kết quả JS_NUT (chưa bấm gì)."""
    san, ma = v["san"], v["ma"]
    if san == "shopee":
        page.goto(SP_URL, wait_until="domcontentloaded"); _cho(page, 5000)
        _ra_dang_nhap(page, san)
        _bam_chu(page, "Đã hiểu"); _cho(page, 600)
        o = page.locator("input[placeholder*='Mã đơn hàng']").first   # "Điền Mã yêu cầu trả hàng/ Mã đơn hàng/ Mã vận đơn…"
        if not o.count():
            raise Dung("không thấy ô tìm đơn ở trang Trả hàng/Hoàn tiền Shopee")
        o.click(); o.fill(ma); page.keyboard.press("Enter"); _cho(page, 4000)
        return page.evaluate(JS_NUT, [ma, NUT[san], ""])
    page.goto(TT_URL, wait_until="domcontentloaded"); _cho(page, 6000)
    _ra_dang_nhap(page, san)
    _bam_chu(page, "Đã hiểu"); _cho(page, 600)
    for _ in range(10):   # "Đang chờ bạn" ~20 đơn/trang → lật trang tới khi thấy
        r = page.evaluate(JS_NUT, [ma, NUT[san], ""])
        if r.get("thay"):
            return r
        nx = page.locator(".p-pagination-item-next, .core-pagination-item-next, [class*=pagination-item-next]")
        if not nx.count() or "disabled" in (nx.first.get_attribute("class") or "") or nx.first.get_attribute("aria-disabled") == "true":
            break
        nx.first.click(); _cho(page, 3000)
    return {"thay": False}


def _anh(page, v, ten_, anh):
    f = os.path.join(ANH_D, f"{v['tem']}-{ten_}.png")
    try:
        page.screenshot(path=f)
        anh.append(f)
    except Exception:
        pass


def lam(page, v, gui, anh):
    """→ (kq "xem" | "gui", tên nút). Dừng (Dung) khi không chắc."""
    r = _mo_don(page, v)
    if not r.get("thay"):
        raise Dung(f"không thấy đơn {v['ma']} ở trang trả hàng {TEN[v['san']]} (sàn đã xử lý xong / hết hạn?)")
    if r.get("nhieu"):
        raise Dung(f"đơn có {r['nhieu']} yêu cầu trả hàng trên sàn — bot không biết kiện này của yêu cầu nào, kho bấm tay đúng yêu cầu")
    if not r.get("nut"):
        raise Dung("đơn không có nút đồng ý (" + (", ".join(r.get("co") or []) or "không nút nào")
                   + ") — có thể đã đồng ý rồi hoặc sàn chưa tới bước xác nhận hàng trả về")
    nut = r["nut"]
    if not gui:
        page.evaluate(JS_NUT, [v["ma"], [nut], "khoanh"]); _cho(page, 500)
        _anh(page, v, "xem-truoc", anh)
        return "xem", nut
    _anh(page, v, "truoc", anh)
    page.evaluate(JS_NUT, [v["ma"], [nut], "bam"]); _cho(page, 2500)
    m = page.locator(".eds-modal__box:visible, [role=dialog]:visible, [class*=modal-content]:visible, [class*=drawer]:visible").last
    if m.count():
        _anh(page, v, "hop-xac-nhan", anh)
        if m.locator("textarea:visible, input[type=file], input[type=radio]:visible").count():
            for chu in ("Hủy", "Huỷ", "Đóng"):
                b = m.locator("button", has_text=chu)
                if b.count():
                    b.first.click(); _cho(page, 800)
                    break
            raise Dung(f"bấm '{nut}' xong sàn hỏi thêm thông tin (chọn/ghi/tải tệp) — bot đã đóng hộp, kho bấm tay theo ảnh")
        for chu in NUT_XAC_NHAN:
            b = m.locator("button:visible", has_text=chu)
            if b.count():
                b.last.click(); _cho(page, 3500)
                break
        else:
            raise Dung(f"bấm '{nut}' xong không thấy nút Xác nhận trong hộp — kho xem ảnh, bấm tay")
    _anh(page, v, "sau", anh)
    r2 = _mo_don(page, v)   # mở lại trang: nút đồng ý của đơn phải mất
    if r2.get("thay") and r2.get("nut"):
        raise Dung(f"đã bấm '{nut}' nhưng mở lại trang nút vẫn còn — kho xem ảnh, bấm tay")
    return "gui", nut


def chay(tem):
    from playwright.sync_api import sync_playwright
    import fcntl
    v = st_doc().get(tem)
    if not v:
        return print("không có việc", tem)
    os.makedirs(ANH_D, exist_ok=True)
    anh, kq, nut, loi = [], "", "", ""
    lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    pw = sync_playwright().start()
    ctx = page = None
    try:
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_viewport_size({"width": 1500, "height": 1000})
        kq, nut = lam(page, v, bool(v.get("gui_that")), anh)
    except Dung as e:
        loi = str(e)
    except Exception as e:
        loi = f"{type(e).__name__}: {str(e)[:200]}"
        if page is not None:
            _anh(page, v, "loi", anh)
    finally:
        for f in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                f()
            except Exception:
                pass
        fcntl.flock(lockf, fcntl.LOCK_UN); lockf.close()
    ket(tem, kq, nut, loi, anh)


def ket(tem, kq, nut, loi, anh):
    """Báo kết quả ngay dưới thẻ /hoan; bấm thật xong → ghi bảng 09 như kho bấm nút Đã duyệt (tắt nhắc)."""
    st = st_doc()
    v = st.get(tem) or {"tem": tem, "san": "", "ma": "", "chat": ""}
    v.update(kq=kq or "loi", nut=nut, loi=loi, xong=now().strftime("%Y-%m-%d %H:%M"))
    san = TEN.get(v.get("san"), "sàn")
    btn = None
    if loi:
        v["tt"] = "loi"
        t = (f"⚠️ <code>{esc(tem)}</code>: bot CHƯA đồng ý được trên {san} (đơn <code>{esc(v.get('ma'))}</code>): {esc(loi)}\n"
             "→ Kho vào sàn bấm <b>đồng ý hoàn / xác nhận nhận hàng</b>, xong bấm nút dưới.")
        btn = [[{"text": "✅ Đã duyệt hoàn trên sàn", "callback_data": f"hs:d:{tem}"[:64]}]]
    elif kq == "xem":
        v["tt"] = "xem"
        t = (f"🔎 <code>{esc(tem)}</code>: bot thấy nút <b>{esc(nut)}</b> của đơn <code>{esc(v.get('ma'))}</code> trên {san} "
             "(khoanh đỏ trong ảnh) — CHƯA bấm vì đang XEM TRƯỚC. Kho bấm tay như cũ. "
             "Ảnh đúng nhiều lần → chủ shop gõ /tuduyet bat để bot tự bấm.")
    else:
        v["tt"] = "xong"
        t = (f"✅ <code>{esc(tem)}</code>: bot đã bấm <b>{esc(nut)}</b> trên {san} (đơn <code>{esc(v.get('ma'))}</code>), "
             "mở lại trang đã hết nút — xong, kho không cần làm gì trên sàn. Đã ghi bảng 09.")
        try:
            import hoan_san
            hoan_san.danh_dau(tem, "d", "Bot", v.get("ma", ""))
        except Exception as e:
            print("tu_duyet: ghi 09 lỗi", e, flush=True)
    st[tem] = v
    st_ghi(st)
    if not v.get("chat"):
        return print(t)
    try:
        tsend(v["chat"], t, btn, reply_to=v.get("mid") or None)
        for f in anh[-2:]:
            TG.reply_photo(TG.mk(v["chat"], v.get("mid") or 0), f, f"{tem} · {os.path.basename(f)}")
    except Exception as e:
        print("tu_duyet: gửi kết quả lỗi", e, flush=True)


# ======================= lệnh =======================
def cmd(m, arg):
    chat, mid, who = m["chat"]["id"], m["message_id"], TK.ten(m.get("from"))
    a = arg.split()
    chu = str((m.get("from") or {}).get("id")) in {str(x) for x in TK.duyet_ids()}
    if a and a[0].lower() in ("bat", "tat"):
        if not chu:
            return tsend(chat, "Chỉ chủ shop bật / tắt được chế độ bot tự đồng ý hoàn trên sàn.", reply_to=mid)
        if a[0].lower() == "bat":
            os.makedirs(os.path.dirname(BAT_F), exist_ok=True)
            open(BAT_F, "w").write(f"{who} {now():%Y-%m-%d %H:%M}\n")
            return tsend(chat, "🤖 Đã BẬT: kho bấm ✅ Nguyên vẹn (kiện khớp sàn) → bot <b>tự bấm đồng ý</b> trên Shopee/TikTok.",
                         reply_to=mid)
        if os.path.exists(BAT_F):
            os.remove(BAT_F)
        return tsend(chat, "🔎 Đã TẮT: bot chỉ tìm nút đồng ý + chụp ảnh, kho bấm tay.", reply_to=mid)
    st = sorted(st_doc().values(), key=lambda x: x.get("luc", ""), reverse=True)
    dem = {}
    for x in st:
        dem[x.get("tt")] = dem.get(x.get("tt"), 0) + 1
    return tsend(chat, "🤖 <b>Bot tự đồng ý hoàn trên sàn</b> khi kho bấm ✅ Nguyên vẹn ở thẻ /hoan 1 kiện và kiện khớp sàn.\n"
                       f"Chế độ: {'🤖 bấm thật' if bat() else '🔎 xem trước (không bấm)'} · đã bấm {dem.get('xong', 0)}, "
                       f"xem trước {dem.get('xem', 0)}, chưa được {dem.get('loi', 0)}\n"
                       + "\n".join(f"• <code>{esc(x['tem'])}</code> {TEN.get(x.get('san'), '')} {esc(x.get('ma', ''))} · "
                                   f"{esc(x.get('tt', ''))} {esc(x.get('loi', '')[:60])}" for x in st[:10]),
                 reply_to=mid)


TK.EXT_CMDS["/tuduyet"] = cmd
TK.EXT_NHOM["/tuduyet"] = ("CHAT_ID", "TICKET_CHAT_ID")

if __name__ == "__main__":
    import lark as Lk
    a = sys.argv[1:] or ["help"]
    if a[0] == "chay" and len(a) > 1:
        TK.init(Lk.load_env(), start_worker=False)
        TG.S["env"] = TG.S.get("env") or Lk.load_env()
        chay(a[1])
    elif a[0] == "xem":
        for v in st_doc().values():
            print(v.get("tem"), v.get("san"), v.get("ma"), v.get("tt"), v.get("nut", ""), v.get("loi", ""))
    else:
        print(__doc__)
