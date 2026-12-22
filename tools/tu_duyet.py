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

Bấm xong bot mở lại trang, THẤY nút đã mất mới báo ✅, ghi bảng 09 "Sàn: kho đã duyệt trên sàn … Bot" → tắt nhắc 2h. Trang không
tải được / nút vẫn còn → báo "CHƯA CHẮC", không ghi 09, vẫn nhắc. Ngay trước khi bấm bot hỏi lại: /tuduyet còn bật không, kho có
vừa sửa kiện sang lỗi/tráo/thiếu không, tem có ra đúng đơn đó không (TikTok).
Không thấy nút / sàn hỏi thêm thông tin / lỗi → bot báo lại thẻ kèm ảnh + nút để kho bấm tay.

CÔNG TẮC: mặc định XEM TRƯỚC — bot tìm đúng nút của đơn trên sàn, khoanh đỏ, chụp màn hình gửi nhóm, KHÔNG bấm (kho vẫn bấm tay).
Chủ shop xem vài lần đúng thì gõ "/tuduyet bat" để bot bấm thật; "/tuduyet tat" để tắt. File logs/tu_duyet_bat.
Chrome: hồ sơ riêng của bot (đăng nhập sàn 1 lần bằng /dangnhapsan, dùng chung với khiếu nại).

  python3 tools/tu_duyet.py chay TEM     # (bot tự gọi khi kho bấm Nguyên vẹn) mở sàn, tìm nút, bấm (nếu đã bật)
  python3 tools/tu_duyet.py xem          # in sổ
"""
import contextlib, fcntl, json, os, re, sys, time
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
CHO_HUY = 60   # giây chờ trước khi bấm thật: kho lỡ tay bấm Nguyên vẹn còn kịp bấm 🛑 (sàn không cho hoàn tác)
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


@contextlib.contextmanager
def _khoa():
    """Khoá sổ khi đọc-sửa-ghi: listener và các lượt chạy nền ghi cùng lúc thì không đè mất việc của nhau."""
    os.makedirs(os.path.dirname(STATE_F), exist_ok=True)
    with open(STATE_F + ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _luu(tem, v):
    with _khoa():
        st = st_doc()
        st[tem] = v
        st_ghi(st)


class Dung(Exception):
    """Dừng có chủ ý (CHƯA đồng ý trên sàn)."""


class ChuaChac(Exception):
    """Đã bấm nút trên sàn nhưng không kiểm được là sàn đã nhận → không báo ✅, không tắt nhắc, kho vào xem."""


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
    if not tra.get("sp") or not str(sp or "").strip():   # không có phiếu trả của đúng tem này → chỉ biết cả đơn gốc, không đủ chắc
        return None, "bot chưa đọc được món khách trả"
    if str(e.get("ma", "")).lower() != str(ma).lower():
        return None, "mã đơn ở phiếu trả và ở trang sàn không trùng nhau"
    if e.get("nut") not in NUT_SAN[san]:
        return None, {"phan_hoi": "sàn còn chờ shop phê duyệt yêu cầu (việc CSKH)",
                      "dang_tra": "sàn chưa ghi kiện về shop"}.get(e.get("nut"), "sàn chưa tới bước xác nhận hàng trả về")
    return {"tem": tem, "ma": ma, "san": san, "sp": str(sp).split(" ‖ ")[0][:140], "mvd": e.get("mvd", "")}, ""


def _phut(luc):
    try:
        return (now() - datetime.strptime(luc, "%Y-%m-%d %H:%M")).total_seconds() / 60
    except (TypeError, ValueError):
        return 1e9


def kho_doi_y(tem):
    """Ngay trước khi bấm: kho đã sửa kiện sang lỗi/tráo/thiếu (bảng 09 hoặc ticket)? → chữ tình trạng, "" nếu vẫn nguyên vẹn."""
    k = tem.lower()
    for r in TG.rows(TK.HOAN, fresh=True):
        if str(r.get("MVĐ", "")).strip().lower() == k and r.get("Tình trạng") in TK.XAU:
            return r["Tình trạng"]
    TG._CACHE.pop(TG.sname(TK.BANG), None)
    for r in TK.all_rows():
        if str(r.get("MVĐ hoàn về") or "").strip().lower() == k and r.get("Tình trạng hàng hoàn") in TK.XAU:
            return r["Tình trạng hàng hoàn"]
    return ""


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
    with _khoa():
        st = st_doc()
        cu = st.get(tem) or {}
        if cu.get("tt") == "xong" and cu.get("gui_that"):
            return None
        if cu.get("tt") in ("chay", "bam") and _phut(cu.get("luc")) < 30:   # quá 30 phút = lượt trước chết giữa chừng → chạy lại
            return "\n🤖 Bot đang làm kiện này trên sàn, xong báo ở đây — chờ bot báo rồi hãy vào sàn.", None
        v.update(chat=str(chat), mid=mid, ai=who, luc=now().strftime("%Y-%m-%d %H:%M"), tt="chay", gui_that=bat())
        st[tem] = v
        st_ghi(st)
    try:
        CHAY(tem)
    except Exception as e:   # không mở được lượt chạy nền → luồng tay cũ
        print("tu_duyet: không chạy nền được", repr(e)[:200], flush=True)
        _luu(tem, dict(v, tt="loi", loi="không chạy nền được"))
        return None
    if v["gui_that"]:
        return (f"\n🤖 Khoảng 1 phút nữa bot tự bấm <b>đồng ý</b> trên {TEN[v['san']]} (đơn <code>{esc(v['ma'])}</code>), xong báo ở "
                "đây — kho KHÔNG cần vào sàn. Lỡ bấm nhầm thì bấm nút dưới ngay.",
                [[{"text": "🛑 Bấm nhầm, dừng", "callback_data": f"td:x:{tem}"[:64]}]])
    return ("\n→ Vào sàn bấm <b>đồng ý hoàn / xác nhận nhận hàng</b>, xong bấm nút dưới.\n🔎 Bot đang tìm nút đồng ý của đơn "
            "này trên sàn để chụp ảnh (xem trước, bot CHƯA bấm).",
            [[{"text": "✅ Đã duyệt hoàn trên sàn", "callback_data": f"hs:d:{tem}"[:64]}]])


def _nhan_bam(tem):
    """Giành quyền bấm ngay trước cú bấm thật. False nếu kho vừa bấm 🛑 (từ đây trở đi 🛑 báo là đã muộn)."""
    with _khoa():
        st = st_doc()
        if (st.get(tem) or {}).get("tt") != "chay":
            return False
        st[tem]["tt"] = "bam"
        st_ghi(st)
        return True


def on_cb(cq, p):
    """td:x:<tem> — kho bấm nhầm Nguyên vẹn → dừng bot, chọn lại tình trạng."""
    if not TK.is_member(cq["from"]["id"]):
        return TK.answer(cq, "Bạn chưa ở nhóm kho / đổi trả", True)
    tem, who = ":".join(p[2:]), TK.ten(cq["from"])
    with _khoa():
        st = st_doc()
        v = st.get(tem) or {}
        kip = v.get("tt") == "chay"
        if kip:
            v.update(tt="dung", loi=f"{who} bấm dừng")
            st_ghi(st)
    if not kip:
        return TK.answer(cq, "Bot đã dừng kiện này rồi" if v.get("tt") == "dung" else
                         "Muộn rồi: bot đã bấm trên sàn hoặc đã làm xong kiện này — xem tin bot báo", True)
    TK.answer(cq, "Đã dừng")
    chat, mid = cq["message"]["chat"]["id"], cq["message"]["message_id"]
    TK.tedit(chat, mid, f"🛑 <code>{esc(tem)}</code>: {esc(who)} dừng, bot KHÔNG bấm đồng ý trên sàn. Chọn lại tình trạng kiện:",
             _nut_tinh_trang(tem))


def _nut_tinh_trang(tem):
    k = tem.lower()
    r = next((x for x in TK.find(tem, open_only=True) if str(x.get("MVĐ hoàn về") or "").strip().lower() == k), None)
    dau = f"tk:t:{r['ID']}" if r else ""
    if not dau:
        r = next((x for x in reversed(TG.rows(TK.HOAN, fresh=True)) if str(x.get("MVĐ", "")).strip().lower() == k), None)
        dau = f"tk:h:{r['_id']}" if r else ""
    return [[{"text": t, "callback_data": f"{dau}:{i}"}] for i, t in enumerate(TK.TINH_TRANG)] if dau else None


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
  const sauDau = h => h !== dau && (dau.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING);
  const khac = new Set([...document.body.innerText.matchAll(/(?:ID đơn hàng|Mã đơn hàng)\s*:?\s*([0-9A-Z]{14,18})\b/g)]
                       .map(x => x[1]).filter(x => x !== ma));   // mã các đơn khác trên trang: chặn thêm, không lấn sang thẻ sau
  const sau = [...document.querySelectorAll('*')].find(h => la(h) && sauDau(h)
    && ((hd.includes(h) && h.textContent.trim().length < 20) || khac.has((h.textContent || '').trim())));
  const trong = x => (dau.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING)
                     && (!sau || (x.compareDocumentPosition(sau) & Node.DOCUMENT_POSITION_FOLLOWING));
  const bs = [...document.querySelectorAll('button')].filter(x => x.offsetParent && trong(x)
    && !x.disabled && x.getAttribute('aria-disabled') !== 'true');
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


JS_MA = r"""() => [...document.body.innerText.matchAll(/(?:ID đơn hàng|Mã đơn hàng)\s*:?\s*(5[78]\d{16}|\d{6}[0-9A-Z]{8})\b/g)]
  .map(x => x[1])"""   # mã đơn của từng thẻ đang hiện, theo thứ tự

# Hỏi đúng ô tìm kiếm của trang Trả hàng TikTok (CHỈ ĐỌC, như doc_san.js __traMaHoanTikTok): tem/đơn → mã đơn của từng yêu cầu
JS_TIM_TT = r"""async (cs) => {
  const e = performance.getEntriesByType('resource').map(x => x.name).find(u => /seller-vn\.tiktok\.com\/api\/.*[?&]oec_seller_id=/.test(u));
  if (!e) return null;
  const q = new URL(e).searchParams, p = new URLSearchParams(), out = {};
  for (const k of ['locale', 'language', 'oec_seller_id', 'seller_id', 'aid', 'app_name']) if (q.get(k)) p.set(k, q.get(k));
  for (const c of cs) {
    const body = {search_condition: {tab: {str_value_list: ['100']}, order_sort_comp: {str_value_list: ['OrderSort_UPADTE_TIME_DESC']},
                  search_numbers: {str_value_list: [c]}}, pagination_type: 0, offset: 0, count: 20, component_version: 'hit_ui_opt'};
    try {
      const j = await (await fetch('/api/v1/reverse/component/orders/list?' + p, {method: 'POST',
        headers: {'content-type': 'application/json'}, body: JSON.stringify(body), credentials: 'include'})).json();
      if (!j.data || !Array.isArray(j.data.cards)) return null;
      out[c] = j.data.cards.map(x => (JSON.stringify(x).match(/"bulk_shipping_popup_print_result_order_id","(\d+)"/) || [])[1] || '');
    } catch (err) { return null; }
  }
  return out; }"""

HOP = "[role=dialog], [role=alertdialog], [class*=modal], [class*=dialog], [class*=drawer], [class*=popconfirm], [class*=popover]"
# Trước khi bấm: đánh dấu các khung nổi đang mở sẵn (trợ lý, quảng cáo…) để không nhầm là hộp xác nhận.
JS_HOP_CU = """(sel) => { for (const x of document.querySelectorAll(sel)) { const r = x.getBoundingClientRect();
  if (r.width && r.height && getComputedStyle(x).visibility !== 'hidden') x.setAttribute('data-td-cu', '1'); } }"""
# Sau khi bấm: hộp MỚI hiện (lấy khung ngoài cùng — nút Xác nhận hay nằm ngoài khung nội dung).
# viec: xem | bam (bấm nút đúng NGUYÊN CHỮ, chỉ khi có đúng 1 nút) | dong
JS_HOP = r"""([sel, chus, viec]) => {
  const hien = x => { const r = x.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(x).visibility !== 'hidden'; };
  const moi = [...document.querySelectorAll(sel)].filter(x => hien(x) && !x.closest('[data-td-cu]'));
  const goc = moi.filter(x => !moi.some(y => y !== x && y.contains(x)));
  const nut = goc.flatMap(g => [...g.querySelectorAll('button, [role=button]')]).filter(hien);
  if (!nut.length) return {hop: false};
  if (goc.some(g => g.querySelector('textarea, select, input:not([type=hidden]), [role=radio], [role=checkbox], [role=combobox], [contenteditable=true]'))
      && viec !== 'dong') return {hop: true, hoi: true};
  const co = nut.map(x => x.innerText.trim());
  if (viec === 'dong') { const b = nut.find(x => ['Hủy', 'Huỷ', 'Hủy bỏ', 'Đóng'].includes(x.innerText.trim())); if (b) b.click(); return {hop: true, dong: !!b}; }
  const ok = nut.filter(x => chus.includes(x.innerText.trim()) && !x.disabled && x.getAttribute('aria-disabled') !== 'true');
  if (viec === 'bam' && ok.length === 1) ok[0].click();
  return {hop: true, ok: ok.length, co: co.filter(Boolean).slice(0, 6)}; }"""


def _doi(page, dk, giay, nhip=700):
    """Chờ tới khi dk() đúng, tối đa `giay` giây. → giá trị cuối."""
    het = now().timestamp() + giay
    while True:
        x = dk()
        if x or now().timestamp() > het:
            return x
        _cho(page, nhip)


def _on_dinh(page, dk, giay):
    """Danh sách mã đơn đọc 2 lần liền giống nhau và thoả dk → danh sách; hết giờ → None."""
    cu = [None]

    def xem():
        ds = page.evaluate(JS_MA)
        ok = ds == cu[0] and dk(ds)
        cu[0] = ds
        return [ds] if ok else None
    x = _doi(page, xem, giay)
    return x[0] if x else None


def _mo_don(page, v):
    """Mở trang trả hàng của sàn tới chỗ thấy đơn v["ma"]. → kết quả JS_NUT (chưa bấm gì).
    Không thấy đơn mà "het": True = trang tải đủ, đã xem hết mọi trang (mới được coi là đơn không còn ở đó)."""
    san, ma = v["san"], v["ma"]
    if san == "shopee":
        page.goto(SP_URL, wait_until="domcontentloaded"); _cho(page, 5000)
        _ra_dang_nhap(page, san)
        _bam_chu(page, "Đã hiểu"); _cho(page, 600)
        o = page.locator("input[placeholder*='Mã đơn hàng']").first   # "Điền Mã yêu cầu trả hàng/ Mã đơn hàng/ Mã vận đơn…"
        if not o.count():
            raise Dung("không thấy ô tìm đơn ở trang Trả hàng/Hoàn tiền Shopee")
        o.click(); o.fill(ma); page.keyboard.press("Enter"); _cho(page, 2500)
        # chờ lọc xong: mọi thẻ đang hiện đều là đơn này (chưa lọc xong thì đếm thiếu yêu cầu của đơn)
        if _on_dinh(page, lambda ds: ds and set(ds) == {ma}, 20) is None:
            if page.evaluate(JS_MA):
                raise Dung("ô tìm đơn Shopee chưa lọc ra đúng đơn")
            return {"thay": False}
        return page.evaluate(JS_NUT, [ma, NUT[san], ""])
    page.goto(TT_URL, wait_until="domcontentloaded"); _cho(page, 3000)
    _doi(page, lambda: "login" in page.url.lower() or page.evaluate(JS_MA), 25)
    _ra_dang_nhap(page, san)
    _bam_chu(page, "Đã hiểu"); _cho(page, 600)
    ds = _on_dinh(page, bool, 10)
    if not ds:
        return {"thay": False}
    for _ in range(30):   # "Đang chờ bạn" ~20 đơn/trang → lật trang tới khi thấy
        r = page.evaluate(JS_NUT, [ma, NUT[san], ""])
        if r.get("thay"):
            return r
        nx = page.locator(".p-pagination-item-next, .core-pagination-item-next, [class*=pagination-item-next]")
        if not nx.count() or "disabled" in (nx.first.get_attribute("class") or "") or nx.first.get_attribute("aria-disabled") == "true":
            return {"thay": False, "het": True}
        nx.first.click(); _cho(page, 800)
        cu, ds = ds, _on_dinh(page, lambda x, cu=ds: x and x != cu, 15)
        if not ds:   # trang sau không tải được → không được coi là đã xem hết
            break
    return {"thay": False}


def _dung_yeu_cau_tiktok(page, v):
    """Tem kho quét phải ra đúng đơn này trên sàn, và đơn chỉ có 1 yêu cầu trả hàng (kể cả yêu cầu đã xong / ở trang khác)."""
    tem, ma = re.sub(r"-\d{3}$", "", v["tem"].strip().upper()), v["ma"]
    kq = _doi(page, lambda: page.evaluate(JS_TIM_TT, [tem, ma]), 10, 2000)
    if not kq:
        raise Dung("không tra được tem trên TikTok nên chưa chắc đúng yêu cầu")
    if set(kq[tem]) != {ma}:
        raise Dung("tem kho quét không ra đúng đơn này trên TikTok")
    if len(kq[ma]) != 1:
        raise Dung(f"đơn có {len(kq[ma])} yêu cầu trả hàng trên sàn — bot không biết kiện này của yêu cầu nào, kho bấm tay đúng yêu cầu")


def _anh(page, v, ten_, anh):
    f = os.path.join(ANH_D, f"{v['tem']}-{ten_}.png")
    try:
        page.screenshot(path=f)
        anh.append(f)
    except Exception:
        pass


def lam(page, v, gui, anh, chan=lambda: ""):
    """→ (kq "xem" | "gui", tên nút). gui: hàm hỏi "còn được bấm thật không", chan: lý do không được bấm nữa — cả hai hỏi NGAY
    trước khi bấm. Không chắc → Dung (chưa đồng ý) / ChuaChac (đã bấm, chưa kiểm được)."""
    r = _mo_don(page, v)
    if not r.get("thay"):
        raise Dung(f"không thấy đơn {v['ma']} ở trang trả hàng {TEN[v['san']]} "
                   + ("(sàn đã xử lý xong / hết hạn?)" if r.get("het") else "(trang sàn chưa tải đủ, hoặc đơn không còn ở đó)"))
    if r.get("nhieu"):
        raise Dung(f"đơn có {r['nhieu']} yêu cầu trả hàng trên sàn — bot không biết kiện này của yêu cầu nào, kho bấm tay đúng yêu cầu")
    if not r.get("nut"):
        raise Dung("đơn không có nút đồng ý (" + (", ".join(r.get("co") or []) or "không nút nào")
                   + ") — có thể đã đồng ý rồi hoặc sàn chưa tới bước xác nhận hàng trả về")
    nut = r["nut"]
    if v["san"] == "tiktok":
        _dung_yeu_cau_tiktok(page, v)
    ly = chan()
    if ly:
        raise Dung(ly)
    if not gui():
        page.evaluate(JS_NUT, [v["ma"], [nut], "khoanh"]); _cho(page, 500)
        _anh(page, v, "xem-truoc", anh)
        return "xem", nut
    _anh(page, v, "truoc", anh)
    page.evaluate(JS_HOP_CU, HOP)
    if page.evaluate(JS_NUT, [v["ma"], [nut], "bam"]).get("nut") != nut:
        raise Dung("trang sàn đổi ngay lúc bot định bấm — bot chưa bấm")
    try:
        return _sau_bam(page, v, nut, anh)
    except (Dung, ChuaChac):
        raise
    except Exception as e:   # mạng rớt / Chrome treo sau khi đã bấm: có thể sàn đã nhận
        raise ChuaChac(f"đã bấm '{nut}' rồi gặp lỗi {type(e).__name__}")


def _sau_bam(page, v, nut, anh):
    chus = list(NUT_XAC_NHAN) + [nut]
    h = _doi(page, lambda: (lambda x: x if x["hop"] else None)(page.evaluate(JS_HOP, [HOP, chus, "xem"])), 6)
    if h:
        _cho(page, 600)   # hộp mở xong hẳn
        h = page.evaluate(JS_HOP, [HOP, chus, "xem"])
        _anh(page, v, "hop-xac-nhan", anh)
        if h.get("hoi") or (h.get("hop") and h.get("ok") != 1):
            page.evaluate(JS_HOP, [HOP, chus, "dong"]); _cho(page, 800)
            if h.get("hoi"):
                raise Dung(f"bấm '{nut}' xong sàn hỏi thêm thông tin (chọn/ghi/tải tệp) — bot không điền, kho bấm tay theo ảnh")
        elif h.get("hop"):
            page.evaluate(JS_HOP, [HOP, chus, "bam"])
            _doi(page, lambda: not page.evaluate(JS_HOP, [HOP, chus, "xem"])["hop"], 8)
    _cho(page, 2500)
    _anh(page, v, "sau", anh)
    for lan in (1, 2):   # mở lại trang: phải THẤY bằng chứng nút đã mất (sàn cập nhật chậm → xem lại 1 lần)
        try:
            r = _mo_don(page, v)
        except Dung:   # đã bấm rồi: trang mở lại không dùng được = chưa kiểm được, KHÔNG phải "chưa đồng ý"
            r = {"thay": False}
        if (r.get("thay") and not r.get("nut") and not r.get("nhieu")) or (v["san"] == "tiktok" and r.get("het")):
            return "gui", nut
        if lan == 1:
            _cho(page, 4000)
    raise ChuaChac(f"đã bấm '{nut}' nhưng mở lại trang " + ("nút vẫn còn" if r.get("nut") else "không kiểm được đơn"))


def chay(tem):
    v = st_doc().get(tem)
    if not v or v.get("tt") != "chay":
        return print("không có việc", tem)
    anh, kq, nut, loi, chac = [], "", "", "", True
    lockf = pw = ctx = page = None

    def chan():
        import hoan_san
        xl = hoan_san.xu_ly().get(tem)
        if xl:
            return f"{xl.get('who', 'kho')} {hoan_san.xl_txt(xl.get('xl', ''))}, bot không bấm thêm"
        x = kho_doi_y(tem)
        return f"kho đã sửa kiện này thành {x}, bot không đồng ý hoàn" if x else ""
    try:
        if v.get("gui_that"):
            time.sleep(CHO_HUY)
            if (st_doc().get(tem) or {}).get("tt") != "chay":
                return print("đã dừng", tem)
        from playwright.sync_api import sync_playwright
        os.makedirs(ANH_D, exist_ok=True)
        lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
        fcntl.flock(lockf, fcntl.LOCK_EX)
        pw = sync_playwright().start()
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_viewport_size({"width": 1500, "height": 1000})
        kq, nut = lam(page, v, lambda: bool(v.get("gui_that")) and bat() and _nhan_bam(tem), anh, chan)   # /tuduyet tat chặn cả việc đang chờ
    except Dung as e:
        loi = str(e)
    except ChuaChac as e:
        loi, chac = str(e), False
    except Exception as e:
        loi = f"{type(e).__name__}: {str(e)[:200]}"
        if page is not None:
            _anh(page, v, "loi", anh)
    finally:
        for f in (lambda: ctx and ctx.close(), lambda: pw and pw.stop(), lambda: lockf and lockf.close()):   # đóng file = nhả khoá
            try:
                f()
            except Exception:
                pass
    if (st_doc().get(tem) or {}).get("tt") == "dung":   # kho bấm 🛑 lúc bot đang mở sàn: bot chưa bấm gì, thẻ đã báo dừng
        return print("đã dừng", tem)
    ket(tem, kq, nut, loi, anh, chac)


def ket(tem, kq, nut, loi, anh, chac=True):
    """Báo kết quả ngay dưới thẻ /hoan; bấm thật xong → ghi bảng 09 như kho bấm nút Đã duyệt (tắt nhắc).
    chac=False: đã bấm mà chưa kiểm được → không ghi 09, không tắt nhắc."""
    v = st_doc().get(tem) or {"tem": tem, "san": "", "ma": "", "chat": ""}
    v.update(kq=kq or "loi", nut=nut, loi=loi, xong=now().strftime("%Y-%m-%d %H:%M"))
    san = TEN.get(v.get("san"), "sàn")
    nut_tay = [[{"text": "✅ Đã duyệt hoàn trên sàn", "callback_data": f"hs:d:{tem}"[:64]}]]
    btn = None
    if loi and not chac:
        v["tt"] = "chua_chac"
        t = (f"⚠️ <code>{esc(tem)}</code>: bot CHƯA CHẮC đã đồng ý xong trên {san} (đơn <code>{esc(v.get('ma'))}</code>): {esc(loi)}\n"
             "→ Kho mở đơn này trên sàn xem: còn nút đồng ý thì bấm, hết nút là đã xong. Rồi bấm nút dưới.")
        btn = nut_tay
    elif loi.endswith(("bot không đồng ý hoàn", "bot không bấm thêm")):   # kho đổi ý / đã báo xử lý → KHÔNG nhắc vào sàn đồng ý
        v["tt"] = "loi"
        t = f"🛑 <code>{esc(tem)}</code>: {esc(loi)} — bot chưa bấm gì trên {san}."
    elif loi:
        v["tt"] = "loi"
        t = (f"⚠️ <code>{esc(tem)}</code>: bot CHƯA đồng ý được trên {san} (đơn <code>{esc(v.get('ma'))}</code>): {esc(loi)}\n"
             "→ Kho vào sàn bấm <b>đồng ý hoàn / xác nhận nhận hàng</b>, xong bấm nút dưới.")
        btn = nut_tay
    elif kq == "xem":
        v["tt"] = "xem"
        t = (f"🔎 <code>{esc(tem)}</code>: bot thấy nút <b>{esc(nut)}</b> của đơn <code>{esc(v.get('ma'))}</code> trên {san} "
             "(khoanh đỏ trong ảnh) — CHƯA bấm vì đang XEM TRƯỚC. Kho bấm tay như cũ. "
             "Ảnh đúng nhiều lần → chủ shop gõ /tuduyet bat để bot tự bấm.")
        if v.get("gui_that"):   # chủ shop tắt giữa chừng: thẻ lúc đầu nói "kho không cần vào sàn" → đưa lại nút tay
            v["gui_that"], btn = False, nut_tay
    else:
        v["tt"] = "xong"
        ghi = "Đã ghi bảng 09."
        try:
            import hoan_san
            hoan_san.danh_dau(tem, "d", "Bot", v.get("ma", ""))
        except Exception as e:
            print("tu_duyet: ghi 09 lỗi", e, flush=True)
            ghi = "Bảng 09 CHƯA ghi được."
        t = (f"✅ <code>{esc(tem)}</code>: bot đã bấm <b>{esc(nut)}</b> trên {san} (đơn <code>{esc(v.get('ma'))}</code>), "
             f"mở lại trang đã hết nút — xong, kho không cần làm gì trên sàn. {ghi}")
    _luu(tem, v)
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
                       f"xem trước {dem.get('xem', 0)}, chưa được {dem.get('loi', 0)}, chưa chắc {dem.get('chua_chac', 0)}\n"
                       + "\n".join(f"• <code>{esc(x['tem'])}</code> {TEN.get(x.get('san'), '')} {esc(x.get('ma', ''))} · "
                                   f"{esc(x.get('tt', ''))} {esc(x.get('loi', '')[:60])}" for x in st[:10]),
                 reply_to=mid)


TK.EXT_CB["td"] = on_cb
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
