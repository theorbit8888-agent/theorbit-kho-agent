#!/usr/bin/env python3
"""KHIẾU NẠI ĐƠN TRẢ CHƯA VỀ KHO (chủ shop chốt 01/12/2026).

Bot vào trang trả hàng Shopee + TikTok, lấy yêu cầu trả hàng CÒN ≤ 1 NGÀY mà sàn/ĐVVC báo hàng trả đã giao cho shop, đối
chiếu bảng 09 · HÀNG HOÀN NHẬN: kiện KHÔNG có ở bảng 09 → báo nhóm Kho, mỗi kiện 2 nút:
  ✅ Có hàng   → kho quét /hoan như thường, KHÔNG khiếu nại
  ❌ Chưa nhận → bot khiếu nại trên sàn đòi hàng: Shopee "Khiếu Nại" lý do "Chưa nhận được hàng trả về";
                 TikTok "Kháng nghị" lý do "Tôi không nhận được kiện hàng hoàn trả" + chi tiết (TikTok chỉ mở form khi kiện trả đã giao
                 hoặc 5 ngày chưa giao; chưa mở → báo CSKH gửi tay khi TikTok cho)
Bot KHÔNG tự khiếu nại khi kho chưa xác nhận "Chưa nhận" (kho có thể đang giữ kiện chưa quét — 01/12: 3 kiện SPX báo giao
29–30/11, bảng 09 chưa có, kho kiểm lại thì có hàng). Lịch: 10h mỗi ngày (chủ shop chốt 01/12).

CÔNG TẮC: mặc định XEM TRƯỚC — bot mở form, chọn lý do, điền mô tả, chụp màn hình gửi nhóm rồi bấm Hủy (chưa gửi). Chủ shop xem
vài lần đúng thì gõ "/khieunai bat" để bot gửi thật; "/khieunai tat" để tắt. File logs/khieu_nai_bat.
Chrome: hồ sơ riêng của bot (nhanh.py). Đăng nhập Shopee + TikTok Seller Center 1 lần: chủ shop gõ /dangnhapsan.

  python3 tools/khieu_nai.py quet [--send]   # đọc 2 sàn + báo nhóm Kho (lịch 10h mỗi ngày)
  python3 tools/khieu_nai.py chay KEY        # (bot tự gọi khi kho bấm Chưa nhận) mở form khiếu nại
  python3 tools/khieu_nai.py login           # mở Chrome có giao diện để đăng nhập 2 sàn
  python3 tools/khieu_nai.py xem             # in sổ
"""
import json, os, re, sys, time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orbit_tg as TG  # noqa: E402
import ticket as TK  # noqa: E402
import nhanh as NH  # noqa: E402
import khung as KH  # noqa: E402

ROOT = TK.ROOT
STATE_F = os.path.join(ROOT, "logs", "khieu_nai.json")
BAT_F = os.path.join(ROOT, "logs", "khieu_nai_bat")
ANH_D = os.path.join(ROOT, "logs", "khieu_nai")
SP_URL = "https://banhang.shopee.vn/portal/sale/returnrefundcancel"
TT_URL = "https://seller-vn.tiktok.com/order/return?tab=800"
LY_DO_SP = "Chưa nhận được hàng trả về"
LY_DO_TT = "Tôi không nhận được kiện hàng hoàn trả"
HAN_GIO = 24      # chỉ lấy yêu cầu còn ≤ 24 giờ (chủ shop: "hạn trả hàng còn lại 1 ngày")
NHAC_GIO = 2      # còn ≤ 2 giờ mà kho chưa bấm → nhắc lại (chỉ khi có lượt chạy thêm, VD chạy tay; lịch chỉ 10h)
TEN = {"shopee": "Shopee", "tiktok": "TikTok"}
esc, tsend, tedit, answer, ten = TK.esc, TK.tsend, TK.tedit, TK.answer, TK.ten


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
    json.dump(st, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def gio_con(txt):
    """"Hết hạn sau 2 giờ" / "1ngày2giờ" / "21giờ23phút" / "6 ngày" → số giờ còn lại (None nếu không đọc được)."""
    t = str(txt or "").lower().replace(" ", "")
    if not t:
        return None
    d = re.search(r"(\d+)ngày", t)
    h = re.search(r"(\d+)giờ", t)
    m = re.search(r"(\d+)phút", t)
    if not (d or h or m):
        return None
    return (int(d.group(1)) * 24 if d else 0) + (int(h.group(1)) if h else 0) + (int(m.group(1)) / 60 if m else 0)


# ======================= đọc sàn (Playwright, hồ sơ Chrome của bot) =======================
JS_SP = r"""() => {
  const t = document.body.innerText; const s = t.slice(Math.max(0, t.search(/\d+ Yêu cầu/)));
  const re = /Mã đơn hàng\n(\w+)\nMã yêu cầu trả hàng\n(\w+)\n([\s\S]*?)(?=\n[^\n]+\nMã đơn hàng\n|$)/g; let m, o = [];
  while ((m = re.exec(s))) { const b = m[3];
    o.push({ma: m[1], rq: m[2], ten: (b.split('\n')[0] || '').slice(0, 80),
            tt: (b.match(/\n(Chờ[^\n]*|Đang[^\n]*|Đã hoàn[^\n]*)\n/) || [])[1] || '',
            han: (b.match(/Hết hạn sau ([^\n]+)/) || [])[1] || '',
            giao: [...b.matchAll(/Đã giao hàng ngày ([\d\/-]+)/g)].map(x => x[1]).pop() || '',
            mvd: (b.match(/\b(SPXVN\w{8,}|GHN\w{6,}|VN\d{9,}\w?)\b/) || [''])[0],
            nut: /\nKhiếu Nại\n/.test(b + '\n')}); }
  return o; }"""

JS_TT = r"""() => {
  const t = document.body.innerText, re = /ID đơn hàng\s*:\s*(5[78]\d{16})/g, pos = []; let m;
  while ((m = re.exec(t))) pos.push([m[1], m.index]);
  return pos.map(([id, i], k) => { const s = t.slice(i, (pos[k + 1] || [0, i + 1500])[1]);
    return {ma: id, rq: id, ten: '', tt: (s.match(/\n(Đang chờ[^\n]*|Yêu cầu[^\n]*|Chờ[^\n]*)\n/) || [])[1] || '',
            kv: (s.match(/Trạng thái kho vận trả hàng\n([^\n]+)\n([^\n]+)/) || []).slice(1).join(' '),
            han: (s.match(/Còn(?: lại)? ([^\n]+)/) || [])[1] || '', mvd: '',
            nut: /\nKháng nghị(?=\n)/.test(s)}; }); }"""


class Dung(Exception):
    """Dừng có chủ ý (chưa gửi khiếu nại)."""


def _cho(page, ms=1200):
    page.wait_for_timeout(ms)


def _ra_dang_nhap(page, san):
    u = page.url.lower()
    if "login" in u or "signin" in u or page.locator("input[type=password]:visible").count():
        raise NH.CanDangNhap(f"Chrome của bot chưa đăng nhập {TEN[san]} Seller Center — chủ shop gõ /dangnhapsan")


def _bam_chu(page, chu):
    """Bấm phần tử nhỏ nhất (lá) có đúng chữ `chu` đang hiện."""
    return page.evaluate("""(chu) => { const e = [...document.querySelectorAll('button, span, div, label, li')].filter(x =>
        x.offsetParent && x.textContent.trim() === chu).sort((a, b) => a.textContent.length - b.textContent.length
        || b.querySelectorAll('*').length - a.querySelectorAll('*').length).pop(); if (e) e.click(); return !!e; }""", chu)


def doc_shopee(page):
    page.goto(SP_URL, wait_until="domcontentloaded"); _cho(page, 5000)
    _ra_dang_nhap(page, "shopee")
    _bam_chu(page, "Đã hiểu"); _cho(page, 600)
    page.evaluate("""() => { const e = [...document.querySelectorAll('*')].find(x => x.childElementCount === 0 &&
        /^Đơn Trả hàng Hoàn tiền/.test(x.textContent.trim())); if (e) e.click(); }"""); _cho(page, 3000)
    chip = page.evaluate("""() => { const b = [...document.querySelectorAll('button, span, div')].filter(x => x.offsetParent &&
        /^Hết hạn trong 1 ngày\s*\(\d+\)$/.test(x.textContent.trim())).pop(); if (b) b.click(); return b ? b.textContent.trim() : ''; }""")
    if not chip:
        return []   # không có bộ lọc = không có yêu cầu sắp hết hạn
    _cho(page, 3500)
    out = []
    for _ in range(5):
        out += page.evaluate(JS_SP)
        nx = page.locator(".eds-pager__page.active + .eds-pager__page")
        if not nx.count():
            break
        nx.first.click(); _cho(page, 3000)
    return [dict(x, san="shopee", gio=gio_con(x["han"])) for x in out]


def doc_tiktok(page):
    page.goto(TT_URL, wait_until="domcontentloaded"); _cho(page, 6000)
    _ra_dang_nhap(page, "tiktok")
    _bam_chu(page, "Đã hiểu"); _cho(page, 600)
    tat = {}
    for _ in range(10):
        for x in page.evaluate(JS_TT):
            tat[x["ma"]] = x
        nx = page.locator(".p-pagination-item-next, .core-pagination-item-next, [class*=pagination-item-next]")
        if not nx.count() or "disabled" in (nx.first.get_attribute("class") or "") or nx.first.get_attribute("aria-disabled") == "true":
            break
        nx.first.click(); _cho(page, 3000)
    return [dict(x, san="tiktok", gio=gio_con(x["han"]), giao=(x.get("kv") or "").replace("Đã giao ", "") if
                 str(x.get("kv") or "").startswith("Đã giao") else "") for x in tat.values()]


def doc_san():
    """→ (danh sách yêu cầu, lỗi theo sàn)."""
    import fcntl
    from playwright.sync_api import sync_playwright
    out, loi = [], {}
    lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        for san, f in (("shopee", doc_shopee), ("tiktok", doc_tiktok)):
            try:
                out += f(page)
            except Exception as e:
                loi[san] = str(e)[:200]
    finally:
        for f in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                f()
            except Exception:
                pass
        fcntl.flock(lockf, fcntl.LOCK_UN); lockf.close()
    return out, loi


DOC = doc_san   # sân thử thay bằng hàm giả


# ======================= lọc + đối chiếu bảng 09 =======================
def can_hoi(x):
    """Yêu cầu cần hỏi kho: còn ≤ 24 giờ, có nút khiếu nại, hàng trả đã giao cho shop (theo sàn/ĐVVC)."""
    if not x.get("nut") or x.get("gio") is None or x["gio"] > HAN_GIO:
        return False
    if x["san"] == "shopee":
        return x.get("tt", "").startswith("Chờ bạn xác nhận hàng trả về")
    # TikTok: có nút Kháng nghị + đếm ngược ≤ 24 giờ (hạn kháng nghị). Kiện trả đã giao / đang giao / đã lấy đều hỏi kho;
    # TikTok chỉ mở form khi kiện đã giao hoặc 5 ngày chưa giao — chưa mở thì bot báo gửi tay.
    return True


def bang09():
    """MVĐ + mã đơn trong bảng 09 (kho đã quét /hoan)."""
    mvd, ma = set(), set()
    for r in TG.rows(TK.HOAN, fresh=True):
        if r.get("MVĐ"):
            mvd.add(str(r["MVĐ"]).strip().upper())
        for x in re.split(r"\s+", str(r.get("Đơn Nhanh") or "")):
            if x:
                ma.add(x.strip().upper())
    return mvd, ma


def _key(x):
    return f"{x['san'][:2]}:{x['rq']}"


def _the(v, them=None):
    han = (now() if not v.get("han_luc") else datetime.strptime(v["han_luc"], "%Y-%m-%d %H:%M"))
    t = KH.the(f"Kiện trả {TEN[v['san']]} chưa thấy về kho", f"{v['ma']}" + (f" · MVĐ trả {v['mvd']}" if v.get("mvd") else ""),
               (f"{TEN[v['san']]} báo hàng trả đã giao cho shop{(' ngày ' + v['giao']) if v.get('giao') else ''}" if v.get("giao")
                or v["san"] == "shopee" else f"TikTok: kiện trả '{v.get('kv') or '?'}', sắp hết hạn kháng nghị")
               + ", bảng 09 chưa có kiện này",
               ["Kho tìm kiện (kể cả lô chưa quét) rồi bấm nút",
                "Có hàng → quét /hoan như thường · Chưa nhận → bot khiếu nại sàn đòi hàng"], "Kho",
               han=f"{han:%H:%M %d/%m}", icon="🔎",
               them=([f"📦 {esc(v['ten'])}"] if v.get("ten") else []) + ([them] if them else []))
    return t


def _nut(v):
    return [[{"text": "✅ Có hàng", "callback_data": f"kn:co:{v['key']}"[:64]},
             {"text": "❌ Chưa nhận → khiếu nại", "callback_data": f"kn:chua:{v['key']}"[:64]}]]


def quet(send=False):
    ds, loi = DOC()
    mvd09, ma09 = bang09()
    st = st_doc()
    out, moi = [], 0
    for x in ds:
        if not can_hoi(x):
            continue
        k = _key(x)
        co = str(x.get("mvd") or "").upper() in mvd09 or str(x["ma"]).upper() in ma09
        v = st.get(k)
        if co:
            if v and v.get("tt") == "cho":
                v.update(tt="co", ai="bảng 09", luc=now().strftime("%Y-%m-%d %H:%M"))
            continue
        han = now() + timedelta(hours=x["gio"])
        if not v:
            v = st[k] = {"key": k, "san": x["san"], "ma": x["ma"], "rq": x["rq"], "mvd": x.get("mvd") or "", "ten": x.get("ten") or "",
                         "giao": x.get("giao") or "", "kv": x.get("kv") or "", "han_luc": han.strftime("%Y-%m-%d %H:%M"), "tt": "cho",
                         "chat": str(TK.E.get("CHAT_ID") or ""), "mid": "", "tao": now().strftime("%Y-%m-%d %H:%M")}
            moi += 1
            out.append(f"MỚI {k} còn {x['gio']:.1f}h")
            if send:
                v["mid"] = tsend(v["chat"], _the(v), _nut(v)) or ""
        else:
            v["han_luc"] = han.strftime("%Y-%m-%d %H:%M")
            if v.get("tt") == "cho" and x["gio"] <= NHAC_GIO and not v.get("nhac"):
                v["nhac"] = now().strftime("%Y-%m-%d %H:%M")
                out.append(f"NHẮC {k} còn {x['gio']:.1f}h")
                if send:
                    tag = esc(str(TK.E.get("KHO_TAG") or "").strip())
                    tsend(v["chat"], f"⏰ <b>Còn ~{max(1, round(x['gio']))} giờ</b> là hết hạn khiếu nại {TEN[v['san']]} đơn "
                                     f"<code>{esc(v['ma'])}</code> — kho bấm <b>Có hàng</b> / <b>Chưa nhận</b> ở thẻ trên. {tag}",
                          reply_to=v.get("mid") or None)
    for san, l in loi.items():
        out.append(f"LỖI đọc {san}: {l}")
        if send and "đăng nhập" in l:
            try:
                NH.bao_loi(l)
            except Exception:
                pass
    st_ghi(st)
    return out


# ======================= nút bấm =======================
def on_cb(cq, p):
    a, k = p[1], ":".join(p[2:])
    st = st_doc()
    v = st.get(k)
    c, mid, who = cq["message"]["chat"]["id"], cq["message"]["message_id"], ten(cq.get("from"))
    if not v or v.get("tt") != "cho":
        return answer(cq, "Thẻ này đã xử lý.", True)
    if a == "co":
        v.update(tt="co", ai=who, luc=now().strftime("%Y-%m-%d %H:%M")); st_ghi(st); answer(cq, "Đã ghi: kho có hàng")
        return tedit(c, mid, _the(v, f"✅ {esc(who)}: kho CÓ hàng → quét <b>/hoan</b> kiện này để bot nhập hoàn. Không khiếu nại."))
    if a != "chua":
        return answer(cq)
    v.update(tt="chay", ai=who, luc=now().strftime("%Y-%m-%d %H:%M"), gui_that=bat()); st_ghi(st)
    answer(cq, "Bot đang mở form khiếu nại…")
    tedit(c, mid, _the(v, f"⏳ {esc(who)}: kho CHƯA nhận → bot đang mở form khiếu nại {TEN[v['san']]} "
                          f"({'GỬI THẬT' if bat() else 'xem trước, chưa gửi'}), xong gửi ảnh vào đây."))
    CHAY(k)


def _chay_nen(k):
    import subprocess
    py = os.path.join(ROOT, ".venv", "bin", "python")
    subprocess.Popen([py if os.path.exists(py) else sys.executable, os.path.abspath(__file__), "chay", k], cwd=ROOT,
                     stdout=open(os.path.join(ROOT, "logs", "khieu_nai.out"), "a"), stderr=subprocess.STDOUT, start_new_session=True)


CHAY = _chay_nen   # sân thử thay bằng hàm giả


# ======================= mở form khiếu nại =======================
def _mo_ta(v, toi_da=250):
    tt = (f"ĐVVC báo đã giao{(' ngày ' + v['giao']) if v.get('giao') else ''}" if v.get("giao") or not v.get("kv")
          else f"Trạng thái kho vận: {v['kv']}")
    return (f"Shop CHƯA NHẬN được hàng trả về. {tt}"
            f"{(' (MVĐ ' + v['mvd'] + ')') if v.get('mvd') else ''} nhưng kho không nhận được kiện. "
            "Đề nghị sàn kiểm tra hành trình và đòi lại hàng / bồi thường cho shop.")[:toi_da]


def _chup_bang_chung(page, ma, chu_kv, path):
    """Bằng chứng khi hàng KHÔNG về (không có ảnh hàng): chụp đúng khung đơn trên trang sàn — mã đơn + hành trình hàng trả
    ("Đã giao hàng ngày …" / "Trạng thái kho vận trả hàng") do chính sàn/ĐVVC ghi. Không chụp được khung → chụp cả trang."""
    h = page.evaluate_handle("""([ma, chu]) => [...document.querySelectorAll('div, tr, section')].filter(x => x.offsetParent
        && (x.innerText || '').includes(ma) && chu.some(c => (x.innerText || '').includes(c)))
        .sort((a, b) => a.innerText.length - b.innerText.length)[0] || null""", [ma, chu_kv])
    e = h.as_element() if h else None
    try:
        (e.screenshot(path=path) if e else page.screenshot(path=path))   # đúng khung đơn (dò 01/12: khung ~1194×230 có "Đã giao")
    except Exception:
        page.screenshot(path=path)
    return path


def _tai_bang_chung(khung, path, page):
    """Ô tải tệp trong hộp khiếu nại → tải ảnh bằng chứng. Ô chỉ nhận video → Dung (bot không có video)."""
    fi = khung.locator("input[type=file]")
    if not fi.count():
        return False
    acc = (fi.first.get_attribute("accept") or "").lower()
    if acc and not any(x in acc for x in ("image", "png", "jpg", "jpeg", "*")):
        raise Dung(f"sàn chỉ nhận tệp '{acc}' (không nhận ảnh) — kho/CSKH gửi tay")
    fi.first.set_input_files(path); _cho(page, 5000)
    return True


def kn_shopee(page, v, gui, anh):
    page.goto(SP_URL, wait_until="domcontentloaded"); _cho(page, 5000)
    _ra_dang_nhap(page, "shopee")
    _bam_chu(page, "Đã hiểu"); _cho(page, 600)
    o = page.locator("input[placeholder*='Mã yêu cầu trả hàng']").first
    o.click(); o.fill(v["rq"]); page.keyboard.press("Enter"); _cho(page, 4000)
    # phần tử CHỨA TRỰC TIẾP mã yêu cầu → tổ tiên gần nhất có nút Khiếu Nại (dò trên trang thật 01/12/2026; tìm xong chỉ còn 1 dòng)
    nut = page.locator("xpath=//*[text()[contains(., '%s')]]/ancestor::*[.//button[normalize-space(.)='Khiếu Nại']][1]"
                       % v["rq"]).first.locator("button", has_text="Khiếu Nại").first
    if not nut.count():
        raise Dung(f"không thấy nút Khiếu Nại của yêu cầu {v['rq']} (đã quá hạn / đã khiếu nại?)")
    bc = _chup_bang_chung(page, v["rq"], ["Đã giao hàng ngày", "Vận chuyển hàng hoàn", v.get("mvd") or "SPXVN"],
                          os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-bang-chung.png"))
    anh.append(bc)
    nut.click(); _cho(page, 2500)
    m = page.locator(".eds-modal__box:visible, [role=dialog]:visible").last
    if "Khiếu nại tới Shopee" not in (m.inner_text() or ""):
        raise Dung("không mở được hộp 'Khiếu nại tới Shopee'")
    m.locator(".eds-selector, .eds-select, [class*=select]").first.click(); _cho(page, 800)
    if not _bam_chu(page, LY_DO_SP):
        raise Dung(f"không có lý do '{LY_DO_SP}'")
    _cho(page, 700)
    m.locator("textarea").first.fill(_mo_ta(v)); _cho(page, 500)
    f = os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-form.png"); page.screenshot(path=f); anh.append(f)
    if not gui:
        m.locator("button", has_text="Hủy").first.click(); _cho(page, 800)
        return "xem"
    m.locator("button", has_text="Tiếp tục").first.click(); _cho(page, 3000)
    f = os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-buoc2.png"); page.screenshot(path=f); anh.append(f)
    m2 = page.locator(".eds-modal__box:visible, [role=dialog]:visible").last
    if m2.count():
        # hàng KHÔNG về nên không có ảnh hàng: bằng chứng = ảnh khung đơn có hành trình "Đã giao" của ĐVVC (chủ shop 01/12)
        if _tai_bang_chung(m2, bc, page):
            f = os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-da-tai.png"); page.screenshot(path=f); anh.append(f)
        for o2 in m2.locator("textarea").all():
            if not (o2.input_value() or "").strip():
                o2.fill(_mo_ta(v)); _cho(page, 400)
    for chu in ("Gửi", "Xác nhận", "Gửi khiếu nại"):
        b = m2.locator("button", has_text=chu) if m2.count() else page.locator("button", has_text=chu)
        if b.count():
            b.last.click(); _cho(page, 3500)
            break
    else:
        raise Dung("không thấy nút gửi ở bước 2 — kho xem ảnh rồi gửi tay")
    f = os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-xong.png"); page.screenshot(path=f); anh.append(f)
    return "gui"


def kn_tiktok(page, v, gui, anh):
    page.goto(TT_URL, wait_until="domcontentloaded"); _cho(page, 6000)
    _ra_dang_nhap(page, "tiktok")
    _bam_chu(page, "Đã hiểu"); _cho(page, 600)
    bc = _chup_bang_chung(page, v["ma"], ["Trạng thái kho vận trả hàng"],
                          os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-bang-chung.png"))
    anh.append(bc)
    ok = page.evaluate("""(id) => { const c = [...document.querySelectorAll('div')].filter(d => (d.innerText || '').includes(id)
        && [...d.querySelectorAll('button')].some(x => x.innerText.trim() === 'Kháng nghị')).sort((a, b) => a.innerText.length
        - b.innerText.length)[0]; if (!c) return false; const b = [...c.querySelectorAll('button')].find(x => x.innerText.trim()
        === 'Kháng nghị'); b.scrollIntoView({block: 'center'}); b.click(); return true; }""", v["ma"])
    if not ok:
        raise Dung(f"không thấy nút Kháng nghị của đơn {v['ma']} ở trang 'Đang chờ bạn'")
    _cho(page, 3500)
    f = os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-form.png"); page.screenshot(path=f); anh.append(f)
    if "Vui lòng đợi đến khi có thể khiếu nại" in (page.inner_text("body") or ""):
        raise Dung("TikTok chưa mở kháng nghị cho đơn này (chỉ cho khi kiện trả đã giao hoặc 5 ngày chưa giao) — CSKH theo dõi, "
                   "gửi kháng nghị tay ngay khi TikTok cho")
    # form dò trên trang thật 01/12/2026 (đơn 587147016895563533): ngăn "core-drawer-content" · "Chọn lý do kháng nghị" (radio)
    # → chọn lý do hiện "Tải bằng chứng lên" (KHÔNG bắt buộc) + ô "Thêm chi tiết" (≤200) → Hủy / Gửi
    d = page.locator("[class*=drawer]:visible", has_text="Chọn lý do kháng nghị").last
    if not d.count():
        raise Dung("không mở được ngăn 'Chọn lý do kháng nghị' của TikTok")
    lb = d.locator("label", has_text=LY_DO_TT).first   # bấm cả <label class=core-radio> (bấm chữ bên trong không chọn — dò 01/12)
    (lb if lb.count() else d.get_by_text(LY_DO_TT, exact=True).first).click(); _cho(page, 1500)
    if not page.evaluate("""(ly) => { const d = [...document.querySelectorAll('[class*=drawer]')].filter(e => e.offsetParent &&
        (e.innerText || '').includes('Chọn lý do kháng nghị')).pop(); if (!d) return false;
        let e = [...d.querySelectorAll('*')].filter(x => x.textContent.trim() === ly).sort((a, b) => a.querySelectorAll('*').length
        - b.querySelectorAll('*').length)[0];
        for (let k = 0; e && k < 6; k++, e = e.parentElement) { const r = e.querySelector('input[type=radio]'); if (r) return r.checked; }
        return false; }""", LY_DO_TT):
        raise Dung(f"chưa chọn được lý do '{LY_DO_TT}'")
    o = d.locator("textarea").first
    if not o.count():
        raise Dung("không thấy ô 'Thêm chi tiết'")
    o.click(); o.fill(_mo_ta(v, 200)); _cho(page, 600)
    try:   # "Tải bằng chứng lên — cải thiện tỷ lệ thành công" (không bắt buộc): ảnh khung đơn có trạng thái kho vận
        _tai_bang_chung(d, bc, page)
    except Dung:
        pass
    f = os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-form2.png"); page.screenshot(path=f); anh.append(f)
    if not gui:
        d.locator("button", has_text="Hủy").first.click(); _cho(page, 1000)
        return "xem"
    b = d.locator("button", has_text="Gửi").last
    if b.is_disabled():
        raise Dung("nút Gửi đang khoá (TikTok đòi thêm thông tin) — CSKH gửi tay theo ảnh")
    b.click(); _cho(page, 4000)
    f = os.path.join(ANH_D, f"{v['key'].replace(':', '-')}-xong.png"); page.screenshot(path=f); anh.append(f)
    if page.locator("[class*=drawer]:visible", has_text="Chọn lý do kháng nghị").count():
        raise Dung("bấm Gửi nhưng ngăn kháng nghị vẫn mở (TikTok báo lỗi?) — CSKH xem ảnh, gửi tay")
    return "gui"


def chay(k):
    from playwright.sync_api import sync_playwright
    import fcntl
    st = st_doc()
    v = st.get(k)
    if not v:
        return print("không có việc", k)
    os.makedirs(ANH_D, exist_ok=True)
    anh, kq, loi = [], "", ""
    lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_viewport_size({"width": 1500, "height": 1000})
        kq = (kn_shopee if v["san"] == "shopee" else kn_tiktok)(page, v, bool(v.get("gui_that")), anh)
    except Dung as e:
        loi = str(e)
    except Exception as e:
        loi = f"{type(e).__name__}: {str(e)[:200]}"
        try:
            f = os.path.join(ANH_D, f"{k.replace(':', '-')}-loi.png"); page.screenshot(path=f); anh.append(f)
        except Exception:
            pass
    finally:
        for f in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                f()
            except Exception:
                pass
        fcntl.flock(lockf, fcntl.LOCK_UN); lockf.close()
    ket(k, kq, loi, anh)


def ket(k, kq, loi, anh):
    st = st_doc()
    v = st[k]
    v.update(kq=kq or "loi", loi=loi, xong=now().strftime("%Y-%m-%d %H:%M"))
    if loi:
        v["tt"] = "loi"
        t = KH.the(f"Bot chưa gửi được khiếu nại {TEN[v['san']]}", v["ma"], loi,
                   [f"Kho/CSKH vào Seller Center gửi tay: lý do '{LY_DO_SP if v['san'] == 'shopee' else LY_DO_TT}', mô tả kèm MVĐ trả",
                    f"Hạn: {v.get('han_luc', '')}"], "Kho / CSKH", icon="⚠️")
    elif kq == "xem":
        v["tt"] = "xem"
        t = KH.the(f"Đã điền khiếu nại {TEN[v['san']]} — XEM TRƯỚC", v["ma"],
                   f"Bot đã chọn lý do '{LY_DO_SP if v['san'] == 'shopee' else LY_DO_TT}' + mô tả như ảnh rồi bấm Hủy "
                   "(CHƯA gửi — chế độ xem trước)",
                   ["Kho/CSKH vào Seller Center gửi khiếu nại y như ảnh trước hạn",
                    "Ảnh đúng nhiều lần → chủ shop gõ /khieunai bat để bot gửi thật"], "Kho / CSKH", icon="🔎")
    else:
        v["tt"] = "gui"
        t = KH.the(f"Bot đã gửi khiếu nại {TEN[v['san']]}", v["ma"],
                   f"Lý do: {LY_DO_SP if v['san'] == 'shopee' else LY_DO_TT} (ảnh kèm theo)",
                   ["CSKH theo dõi phản hồi của sàn ở mục " + ("'Đã khiếu nại đến Shopee'" if v["san"] == "shopee"
                                                                  else "'Đã khiếu nại/tranh chấp' (TikTok)")], "CSKH", icon="✅")
    st_ghi(st)
    try:
        tsend(v["chat"], t, reply_to=v.get("mid") or None)
        for f in anh[-3:]:
            TG.reply_photo(TG.mk(v["chat"], v.get("mid") or 0), f, f"{k} · {os.path.basename(f)}")
    except Exception as e:
        print("khieu_nai: gửi kết quả lỗi", e, flush=True)


# ======================= lệnh =======================
def cmd(m, arg):
    chat, mid, who = m["chat"]["id"], m["message_id"], ten(m.get("from"))
    a = arg.split()
    chu = str((m.get("from") or {}).get("id")) in {str(x) for x in TK.duyet_ids()}
    if a and a[0].lower() in ("bat", "tat"):
        if not chu:
            return tsend(chat, "Chỉ chủ shop bật / tắt được chế độ gửi khiếu nại thật.", reply_to=mid)
        if a[0].lower() == "bat":
            os.makedirs(os.path.dirname(BAT_F), exist_ok=True)
            open(BAT_F, "w").write(f"{who} {now():%Y-%m-%d %H:%M}\n")
            return tsend(chat, "📨 Đã BẬT: kho bấm 'Chưa nhận' → bot <b>gửi khiếu nại thật</b> trên sàn.", reply_to=mid)
        if os.path.exists(BAT_F):
            os.remove(BAT_F)
        return tsend(chat, "🔎 Đã TẮT: bot chỉ điền form khiếu nại + chụp màn hình, không gửi.", reply_to=mid)
    st = st_doc()
    cho = [v for v in st.values() if v.get("tt") == "cho"]
    return tsend(chat, "🔎 <b>Khiếu nại đơn trả chưa về</b> — bot tự đọc Shopee/TikTok lúc 10h mỗi ngày.\n"
                       f"Chế độ: {'📨 gửi thật' if bat() else '🔎 xem trước (không gửi)'} · đang chờ kho bấm: {len(cho)}\n"
                       + "\n".join(f"• {TEN[v['san']]} <code>{esc(v['ma'])}</code> · hạn {esc(v.get('han_luc', ''))}" for v in cho[:15]),
                 reply_to=mid)


def cmd_dangnhap(m, arg):
    if str((m.get("from") or {}).get("id")) not in {str(x) for x in TK.duyet_ids()}:
        return tsend(m["chat"]["id"], "Chỉ chủ shop dùng lệnh này.")
    import subprocess
    py = os.path.join(ROOT, ".venv", "bin", "python")
    subprocess.Popen([py if os.path.exists(py) else sys.executable, os.path.abspath(__file__), "login"], cwd=ROOT,
                     stdout=open(os.path.join(ROOT, "logs", "khieu_nai.out"), "a"), stderr=subprocess.STDOUT, start_new_session=True)
    return tsend(m["chat"]["id"], "🔑 Đã mở Chrome riêng của bot trên máy chủ, 2 tab Shopee + TikTok Seller Center: đăng nhập "
                                  "cả 2 trong 30 phút (có OTP thì nhập), xong đóng cửa sổ. Bot dùng để đọc trả hàng + khiếu nại.")


def login(phut=30):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = NH._ctx(pw, headless=False)
        p1 = ctx.pages[0] if ctx.pages else ctx.new_page()
        p1.goto(SP_URL)
        p2 = ctx.new_page(); p2.goto(TT_URL)
        t0 = time.time()
        while time.time() - t0 < phut * 60 and ctx.pages:
            time.sleep(5)
        try:
            ctx.close()
        except Exception:
            pass


TK.EXT_CMDS["/khieunai"] = cmd
TK.EXT_NHOM["/khieunai"] = ("CHAT_ID", "TICKET_CHAT_ID")
TK.EXT_CMDS["/dangnhapsan"] = cmd_dangnhap
TK.EXT_CB["kn"] = on_cb

if __name__ == "__main__":
    import lark as Lk
    a = sys.argv[1:] or ["help"]
    if a[0] in ("quet", "chay"):
        TK.init(Lk.load_env(), start_worker=False)
        TG.S["env"] = TG.S.get("env") or Lk.load_env()
    if a[0] == "quet":
        for l in quet("--send" in a):
            print("khieu_nai:", l, flush=True)
    elif a[0] == "chay" and len(a) > 1:
        chay(a[1])
    elif a[0] == "login":
        login()
    elif a[0] == "xem":
        for v in st_doc().values():
            print(v["key"], v["ma"], v.get("mvd"), v.get("han_luc"), v.get("tt"), v.get("loi", ""))
    else:
        print(__doc__)
