#!/usr/bin/env python3
"""NHẬP HOÀN KHO TỰ ĐỘNG 13h (chủ shop chốt 30/11/2026; 02/12/2026: "khi nào có đơn hoàn kho chụp báo vô thì cứ 13 giờ phải làm
đơn hoàn, đừng kiểu 13 giờ hôm sau mới làm đơn của hôm trước"): MỌI kiện hoàn kho đã báo tới lúc chạy (cả kiện quét sáng
nay, cả kiện còn sót hôm trước) mà Nhanh chưa nhập →
bot tự nhập hoàn kho trên Nhanh. Kiện thiếu → để nguyên, KHÔNG nhập (giữ khiếu nại HHV).
Kiện LỖI (Không nguyên vẹn, chủ shop 01/12) → nhập hoàn như thường rồi Xuất nhập kho › Xuất kho loại "Khác" đúng món lỗi,
ghi chú = MVĐ kiện lỗi (ghi sổ tru_ton để tru_ton.py không trừ lần 2).
Kiện BỊ TRÁO (video chủ shop 30/11 16:41) → nhập SL MẤT (không cộng tồn) + đền bù "Chưa khiếu nại" → Nhanh tạo đơn
"<mã sàn>L" → Đổi trạng thái Thành công; CSKH khiếu nại sàn. Làm xong ghi cột TRẠNG THÁI = HOÀN THÀNH.

Phân loại từng dòng 09 (Ngày ≤ hôm nay, ✅ Nguyên vẹn, cột "Nhập hoàn Nhanh" trống; chạy tay kèm ngày = chỉ ngày đó):
  • Nhanh đã nhập rồi (phiếu nhập trả / đơn trả R / Đã chuyển hoàn) → bỏ qua (nhap_hoan.dong_bo tự ✅)
  • Đơn đổi hàng (tem "-001", đơn đi đổi) → đơn về đổi (don_ve.py; Lưu thật theo công tắc /dondoi_ve bat)
  • Đơn TikTok / Shopee → trang Nhập hoàn kho (SOP mục A), như kho làm tay (dò trên Nhanh thật 30/11/2026):
      nhanh.vn/ecommerce/manage/addreturn?appId=8855 (TikTok) / 8195 (Shopee)
      1. biên bản hôm nay "<id> - dd/mm - KHO TỔNG - CN QUẬN 2 - JT Express (TikTok) / SPX Express (Shopee)";
         chưa có → "+" Thêm biên bản: Kho TỔNG Q2, hãng, Nhận HVC hoàn về, Biên bản Tiktok/Shopee,
         ghi chú "NHẬP HÀNG HOÀN NGÀY dd/mm (bot)" — y biên bản kho tạo tay (3874, 3869…)
      2. ô quét chọn "ID đơn hàng trên sàn TMĐT" → gõ mã đơn sàn (cột "Đơn Nhanh" bảng 09) → Enter
      3. mỗi dòng sản phẩm: SL khách nhận = SL xuất − SL kiện về (Nhanh hay tự điền SL khách nhận = SL xuất sau khi quét
         → SL hoàn 0, nên bot luôn tự điền), SL mất để trống → KIỂM SL hoàn = SL kiện về từng dòng
      4. Xác nhận → đơn hiện ở "Đơn hàng đã xác nhận hoàn"
  • Đơn ngoài sàn (web) hoàn ĐVVC → Nhanh tự cộng khi "Đã chuyển hoàn"; chưa → báo kho
  • Không chắc (kho ghi "THỰC NHẬN"/sửa tay, món không khớp đơn, nhiều kiện lệch) → KHÔNG nhập, báo kho làm tay
Xong: ghi cột "Nhập hoàn Nhanh" ở bảng 09 + báo nhóm Kho (đã nhập / để nguyên vì không nguyên vẹn / cần làm tay).
Tắt: knowledge/canh_bao.json "nhap_hoan_tu_dong": false.

  python3 tools/hoan_tu_dong.py xem [YYYY-MM-DD]     # in bot SẼ làm gì (không mở Nhanh)
  python3 tools/hoan_tu_dong.py chay [--send]        # lịch 13h (launchd vn.theorbit.kho-agent.hoan13h)
"""
import json, os, re, sys, unicodedata
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orbit_tg as TG  # noqa: E402
import ticket as TK  # noqa: E402
import nhanh as NH  # noqa: E402

ROOT = TK.ROOT
ANH_D = os.path.join(ROOT, "logs", "hoan_tu_dong")
COT = "Nhập hoàn Nhanh"
COT_TT = "TRẠNG THÁI"   # cột kho tự tạo ở bảng 09 (HOÀN THÀNH / CHỜ XỬ LÝ); bot làm xong ghi HOÀN THÀNH (chủ shop chốt 30/11)
SAN = {"tiktok": {"app": "8855", "hang": "JT Express", "bb": "Biên bản Tiktok", "ten": "TikTok"},
       "shopee": {"app": "8195", "hang": "SPX Express", "bb": "Biên bản Shopee", "ten": "Shopee"}}
KHO_TEN = "KHO TỔNG - CN QUẬN 2"
import khung as _KH  # noqa: E402
esc = _KH.esc   # không escape dấu " (tin Telegram HTML)


def now():
    return datetime.now()


def bat():
    try:
        return json.load(open(os.path.join(ROOT, "knowledge", "canh_bao.json"), encoding="utf-8")).get("nhap_hoan_tu_dong", True)
    except Exception:
        return True


def tu_ngay():
    """Chỉ đụng kiện nhận TỪ ngày này (dòng 2–298 bảng 09 kho đã nhập tay trước 30/11/2026). canh_bao.json nhap_hoan_tu_ngay."""
    try:
        return json.load(open(os.path.join(ROOT, "knowledge", "canh_bao.json"), encoding="utf-8")).get("nhap_hoan_tu_ngay") or "2026-11-30"
    except Exception:
        return "2026-11-30"


def _sku(x):
    return re.sub(r"\s+", "", str(x or "")).upper().replace("–", "-")


def _bo_dau(t):
    t = unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


_MAU = {"TRANG": "WHITE", "WHITE": "TRANG", "DEN": "BLACK", "BLACK": "DEN", "XANH": "BLUE", "BLUE": "XANH"}


def _sku_gan(sku, co):
    """Kho ghi SKU khác Nhanh chỉ ở chữ MÀU (02/12/2026: kho "TS-I3-PRERICH-TRANG-L", Nhanh "TS-I3-PRERICH-WHITE-L") → mã trong
    đơn nếu khớp DUY NHẤT (cùng mẫu, cùng size, chỉ khác/thiếu chữ màu). Không chắc → giữ nguyên (bot báo sai món)."""
    if sku in co:
        return sku
    p = sku.split("-")
    ra = []
    for k in co:
        q = k.split("-")
        if q[-1] != p[-1] or q[:3] != p[:3]:
            continue
        a, b = [x for x in p[3:-1]], [x for x in q[3:-1]]
        if [_MAU.get(x, x) for x in a] == b or a == [] or b == []:
            ra.append(k)
    return ra[0] if len(ra) == 1 else sku


def mon_kien(r):
    """Món trong KIỆN (phần trước "‖" của cột Sản phẩm) → ([(SKU, SL, tên)], lý do không chắc)."""
    sp = str(r.get("Sản phẩm") or "")
    kien = sp.split("‖")[0]
    if re.search(r"THỰC NHẬN|sửa|không phải", kien, re.I):
        return [], "kho ghi tay món thực nhận khác đơn"
    out = [(_sku(sku), int(n), ten.strip())   # "Tên (SKU) x1"
           for ten, sku, n in re.findall(r"([^;()]+?)\s*\(([A-Z0-9][A-Z0-9\-–]+)\)\s*x\s*(\d+)", kien)]
    if not out:   # "SKU x1"
        out = [(_sku(sku), int(n), "") for sku, n in re.findall(r"\b([A-Z0-9]+(?:[\-–][A-Z0-9]+)+)\s*x\s*(\d+)", kien)]
    return out, ("" if out else "không đọc được món trong kiện")


def den_bu(r):
    """Kiện tráo: ticket HHV đã đóng vì sàn quá hạn / từ chối → "Không được đền bù"; sàn chấp nhận → "Đã đền bù";
    còn lại "Chưa khiếu nại" (bot / CSKH đang khiếu nại)."""
    try:
        for t in TK.find(str(r.get("MVĐ") or "")) + ([TK.get(r["Ticket"])] if r.get("Ticket") else []):
            if t and TK.TEN_LOAI.get(t.get("Loại")) == "hoan":
                kq = str(t.get("Duyệt") or "")
                if "QUÁ HẠN" in kq or "TỪ CHỐI" in kq:
                    return "Không được đền bù"
                if "CHẤP NHẬN" in kq:
                    return "Đã đền bù"
    except Exception:
        pass
    return "Chưa khiếu nại"


def _trong_luot(r, ngay=None):
    """Dòng 09 thuộc lượt chạy: ngay=None (lịch 13h) → mọi kiện từ tu_ngay() tới HÔM NAY; có ngày → đúng ngày đó."""
    d = str(r.get("Ngày") or "")[:10]
    if not d or not r.get("Người nhận") or d < tu_ngay():
        return False
    return d == ngay if ngay else d <= now().strftime("%Y-%m-%d")


def _dong_ngay(ngay=None):
    """Dòng 09 của lượt bot còn phải xem (chưa ghi Nhập hoàn / Đơn về, kho chưa tự ghi trạng thái)."""
    import nhap_hoan as NHH
    return [r for r in TG.rows(TK.HOAN, fresh=True)
            if _trong_luot(r, ngay) and not (r.get(COT) or r.get("Đơn về Nhanh") or NHH.tt_tay(r))]


JS_TT_TEM = r"""async (tems) => { const e = performance.getEntriesByType('resource').map(x => x.name)
  .find(u => /seller-vn\.tiktok\.com\/api\/.*[?&]oec_seller_id=/.test(u)); if (!e) return {};
  const q = new URL(e).searchParams, p = new URLSearchParams();
  for (const k of ['locale', 'language', 'oec_seller_id', 'seller_id', 'aid', 'app_name']) if (q.get(k)) p.set(k, q.get(k));
  const out = {};
  for (const c of tems) { try {
    const body = {search_condition: {tab: {str_value_list: ['100']}, order_sort_comp: {str_value_list: ['OrderSort_UPADTE_TIME_DESC']},
      search_numbers: {str_value_list: [c]}}, pagination_type: 0, offset: 0, count: 20, component_version: 'hit_ui_opt'};
    const j = await (await fetch('/api/v1/reverse/component/orders/list?' + p, {method: 'POST', headers: {'content-type':
      'application/json'}, body: JSON.stringify(body), credentials: 'include'})).json();
    const ids = [...new Set((JSON.stringify(j.data?.cards || []).match(/5[78]\d{16}/g) || []))];
    if (ids.length === 1) out[c] = ids[0]; } catch (err) {} }
  return out; }"""


def tra_tem_san(tems):
    """Tem hoàn kho quét mà Nhanh chưa ra đơn → tra trên trang Trả hàng của sàn (CHỈ ĐỌC) → {tem: (mã đơn sàn, kênh)}.
    TikTok: API ô tìm kiếm (search_numbers) · Shopee: ô "Mã yêu cầu trả hàng/ Mã đơn hàng/ Mã vận đơn hàng hoàn".
    02/12/2026: VTPVN9056819272 → TikTok 587217423655077083; spxvn06510502694b → Shopee 261104E83UX8D1 (kho làm tay mới ra)."""
    import fcntl
    from playwright.sync_api import sync_playwright
    import khieu_nai as KN
    out = {}
    lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        shopee = [t for t in tems if t.upper().startswith(("SPX", "SPR"))]
        for san in ("tiktok", "shopee"):
            con = [t for t in tems if t not in out and ((t in shopee) == (san == "shopee") or san == "shopee")]
            if not con:
                continue
            try:
                if san == "tiktok":
                    page.goto(KN.TT_URL, wait_until="domcontentloaded"); _cho(page, 6000)
                    for t, ma in (page.evaluate(JS_TT_TEM, [t.upper() for t in con]) or {}).items():
                        out[next(x for x in con if x.upper() == t)] = (ma, "tiktok")
                else:
                    page.goto(KN.SP_URL, wait_until="domcontentloaded"); _cho(page, 5000)
                    KN._bam_chu(page, "Đã hiểu")
                    for t in con:
                        o = page.locator("input[placeholder*='Mã yêu cầu trả hàng']").first
                        o.click(); o.fill(t.upper()); page.keyboard.press("Enter"); _cho(page, 3500)
                        b = page.inner_text("body") or ""
                        m = re.search(r"\n1 Yêu cầu\n[\s\S]*?Mã đơn hàng\n(\w{14})\n", b)
                        if m:
                            out[t] = (m.group(1), "shopee")
            except Exception as e:
                print("hoan_tu_dong: tra tem", san, "lỗi", str(e)[:120], flush=True)
    finally:
        for f in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                f()
            except Exception:
                pass
        fcntl.flock(lockf, fcntl.LOCK_UN); lockf.close()
    return out


TRA_TEM = tra_tem_san   # sân thử thay bằng hàm giả
BO_SUNG = NH.bo_sung_don


def chuan_bi(ngay=None):
    """Trước khi phân loại (chủ shop 02/12/2026 "đảm bảo tự động hoá hết"): (1) tem không ra đơn → tra trên sàn, ghi sổ mã hoàn
    + cột "Đơn Nhanh"; (2) đơn ngoài 14 ngày của cache → tra thẳng Nhanh (kèm đơn gốc của đơn đi đổi). → dòng log."""
    out = []
    rows = [r for r in _dong_ngay(ngay) if "KHÔNG VỀ" not in str(r.get("Tình trạng") or "").upper()]
    moi = BO_SUNG([r.get("Đơn Nhanh") or r.get("MVĐ") for r in rows])   # trước: tra thẳng Nhanh (MVĐ gửi / mã đơn)
    thieu = [r for r in rows if not r.get("Đơn Nhanh") and not NH.don_theo_ma(r.get("MVĐ")) and not NH.goc_hoan(r.get("MVĐ"))
             and not re.search(r"-\d{3}$", str(r.get("MVĐ") or ""))]   # tem "-001" = JT đơn ngoài sàn, không tra sàn
    if thieu:
        ra = TRA_TEM([str(r["MVĐ"]).strip() for r in thieu])
        for r in thieu:
            t = str(r["MVĐ"]).strip()
            if t in ra:
                ma, kenh = ra[t]
                NH.ghi_ma_hoan({t: ma}, kenh)
                try:
                    TG.kho("update", table=TG.sname(TK.HOAN), id=r["_id"], fields={"Đơn Nhanh": ma})
                except Exception as e:
                    print("hoan_tu_dong: ghi Đơn Nhanh lỗi", e, flush=True)
                r["Đơn Nhanh"] = ma
                out.append(f"tem {t} → {kenh} {ma}")
            else:
                out.append(f"tem {t}: sàn không ra đơn")
        TG._CACHE.pop(TG.sname(TK.HOAN), None)
        moi += BO_SUNG([r.get("Đơn Nhanh") for r in thieu if r.get("Đơn Nhanh")])   # đơn vừa tra ra trên sàn
    if moi:
        out.append(f"tra thẳng Nhanh thêm {moi} đơn ngoài 14 ngày")
    return out


def phan_loai(ngay=None):
    """→ {"san": {"tiktok": {ma_san: {...}}, "shopee": {...}}, "doi": [...], "xau": [...], "da": [...], "tay": [...]}"""
    hom_nay = now().strftime("%Y-%m-%d")
    import nhap_hoan as NHH
    N = NHH.Nhanh()
    kq = {"ngay": ngay or hom_nay, "tat_ca": not ngay, "san": {"tiktok": {}, "shopee": {}}, "doi": [], "xau": [], "da": [], "tay": []}
    for r in TG.rows(TK.HOAN, fresh=True):
        if not _trong_luot(r, ngay):
            continue
        mvd = r.get("MVĐ")
        if r.get(COT) or r.get("Đơn về Nhanh"):
            kq["da"].append((mvd, "bảng 09 đã ghi"))
            continue
        if NHH.tt_tay(r):   # kho ghi HOÀN THÀNH / CHỜ XỬ LÝ = đã nhập trên Nhanh → không đụng
            kq["da"].append((mvd, f"kho ghi {NHH.tt_tay(r)}"))
            continue
        trao = "tráo" in str(r.get("Tình trạng") or "").lower()   # video 30/11: tráo → nhập SL MẤT, không cộng tồn
        loi = "không nguyên" in str(r.get("Tình trạng") or "").lower()   # chủ shop 01/12: lỗi → nhập như thường + XUẤT KHÁC
        if not trao and not loi and ("Nguyên vẹn" not in str(r.get("Tình trạng") or "") or NHH._xau(r)):
            kq["xau"].append((mvd, r.get("Tình trạng") or "chưa ghi tình trạng"))
            continue
        if not trao:
            ok, ly = N.da_nhap(mvd, r.get("Đơn Nhanh"))
            if ok:
                kq["da"].append((mvd, ly))
                continue
        o = NH.don_theo_ma(r.get("Đơn Nhanh")) or NH.don_theo_ma(mvd)
        if not o:
            kq["tay"].append((mvd, "Nhanh chưa thấy đơn"))
            continue
        if trao and o.get("ma_san") and NH.don_theo_ma(o["ma_san"] + "L"):
            kq["da"].append((mvd, f"Nhanh đã có đơn mất {o['ma_san']}L"))
            continue
        if not trao and (o.get("goc_doi") or str(mvd or "").endswith("-001")):
            kq["doi"].append({"r": r, "o": o})
            continue
        if o["kenh"] not in SAN:
            kq["tay"].append((mvd, f"đơn ngoài sàn {o['id']} ({o.get('st_ten') or o.get('st')}) — Nhanh chưa ghi Đã chuyển hoàn"))
            continue
        mon, ly = mon_kien(r)
        co = {_sku(p.get("ma")): int(p.get("sl") or 1) for p in (o.get("sp") or []) + (o.get("qua") or [])}   # + quà tặng (02/12)
        if ly and sum(co.values()) == 1 and not (o.get("qua") or []):   # đơn đúng 1 cái → kiện là món đó (kho ghi thiếu "x1")
            mon, ly = [(next(iter(co)), 1, "")], ""
        if ly:
            kq["tay"].append((mvd, ly))
            continue
        mon = [(_sku_gan(s, co), n, t) for s, n, t in mon]   # "PRERICH-TRANG-L" ↔ Nhanh "PRERICH-WHITE-L"
        sai = [s for s, n, _ in mon if s not in co]
        if sai:
            # chủ shop chốt 01/12/2026: kiện nguyên vẹn nhưng SAI SẢN PHẨM / SAI SIZE so với đơn → bot KHÔNG nhập, kho tự xử lý
            kq["tay"].append((mvd, f"đơn {o.get('ma_san') or o['id']}: nguyên vẹn nhưng SAI MÓN/SIZE — kiện có "
                                   f"{', '.join(sai)}, đơn gồm {', '.join(co) or '?'} → bot không nhập, kho tự xử lý"))
            continue
        d = kq["san"][o["kenh"]].setdefault(o["ma_san"], {"o": o, "rows": [], "mon": {}, "ten": {}, "trao": trao,
                                                           "qua": {_sku(q.get("ma")) for q in o.get("qua") or []},
                                                           "den_bu": den_bu(r) if trao else ""})
        if d["trao"] != trao:
            kq["tay"].append((mvd, "cùng đơn có kiện nguyên vẹn lẫn kiện tráo"))
            del kq["san"][o["kenh"]][o["ma_san"]]
            continue
        d["rows"].append(r)
        for s, n, ten in mon:
            d["mon"][s] = d["mon"].get(s, 0) + n
            d["ten"][s] = ten
            if loi:   # món lỗi: sau khi nhập hoàn → phiếu XUẤT KHÁC, ghi chú MVĐ kiện lỗi
                x = d.setdefault("xuat", {})
                x[s] = x.get(s, 0) + n
                d.setdefault("mvd_loi", []).append(str(mvd))
    for k in SAN:   # nhiều kiện cùng đơn mà tổng vượt SL xuất → không chắc
        for ma, d in list(kq["san"][k].items()):
            co = {_sku(p.get("ma")): int(p.get("sl") or 1) for p in (d["o"].get("sp") or []) + (d["o"].get("qua") or [])}
            if any(n > co.get(s, 0) for s, n in d["mon"].items()):
                kq["tay"].append((ma, "tổng món các kiện vượt số trong đơn"))
                del kq["san"][k][ma]
    return kq


# ======================= Playwright =======================
class Dung(Exception):
    pass


def _cho(page, ms=1200):
    page.wait_for_timeout(ms)


def _chon_o(o, nhan):
    """Chọn 1 ô <select> trong hộp Thêm biên bản. Từ 04/12/2026 Nhanh điền sẵn + KHOÁ ô "Loại biên bản" (Nhận HVC hoàn
    về) và "Biên bản sàn" (Biên bản Tiktok/Shopee) → select_option chờ ô mở khoá 30s rồi lỗi (lượt 13h 04/12 kẹt cả
    loạt). Ô đã đúng thì bỏ qua; khoá mà sai thì dừng, không tạo biên bản sai."""
    hien = (o.evaluate("s => s.selectedIndex < 0 ? '' : s.options[s.selectedIndex].text") or "").strip()
    if hien == nhan:
        return
    if o.is_disabled():
        raise Dung(f"ô trong hộp Thêm biên bản bị Nhanh khoá ở '{hien}', cần '{nhan}' — không tạo")
    o.select_option(label=nhan)


# Tên hãng đúng như ô "Hãng vận chuyển" trong bảng Thêm biên bản (Nhanh 01/12/2026). Nhanh CHỈ cho nhập đơn vào biên
# bản CÙNG hãng với đơn ("Đơn hàng thuộc hãng vận chuyển khác") → đơn Shopee đi GHN/VNPost cần biên bản GHN/VNPost riêng.
HANG = ["Viettel Post", "Giaohangnhanh", "Giao hàng tiết kiệm", "Tự Vận Chuyển", "Ahamove", "Việt Nam Post", "JT Express",
        "EMS", "Best Express", "SuperShip", "SPX Express", "Grab Express"]
_HANG_GOI = {"ghn": "Giaohangnhanh", "giaohangnhanh": "Giaohangnhanh", "ghtk": "Giao hàng tiết kiệm",
             "giaohangtietkiem": "Giao hàng tiết kiệm", "vnpost": "Việt Nam Post", "vietnampost": "Việt Nam Post",
             "buudien": "Việt Nam Post", "jt": "JT Express", "jtexpress": "JT Express", "j&t": "JT Express",
             "jandtexpress": "JT Express", "spx": "SPX Express", "spxexpress": "SPX Express", "shopeeexpress": "SPX Express",
             "viettelpost": "Viettel Post", "vtp": "Viettel Post", "bestexpress": "Best Express", "ems": "EMS",
             "ahamove": "Ahamove", "grabexpress": "Grab Express", "supership": "SuperShip"}


def hang_cua(o, k):
    """Hãng của đơn (cột dvvc trong cache Nhanh) → tên trong ô Hãng vận chuyển. Không rõ → hãng mặc định của sàn."""
    t = re.sub(r"[^a-z0-9&]", "", _bo_dau(o.get("dvvc") or "").replace("đ", "d"))
    if not t or t.startswith("tuvan"):   # "Tự Vận Chuyển": Nhanh nhận vào biên bản JT/SPX (thử thật 01–02/12/2026)
        return SAN[k]["hang"]
    if t in _HANG_GOI:
        return _HANG_GOI[t]
    for h in HANG:
        if re.sub(r"[^a-z0-9&]", "", _bo_dau(h)) == t:
            return h
    for g, h in _HANG_GOI.items():
        if len(g) > 3 and g in t:
            return h
    return SAN[k]["hang"]


def bien_ban(page, k, log, hang=None):
    """Chọn biên bản hôm nay của sàn k theo HÃNG của đơn (mặc định JT/SPX; Nhận HVC hoàn về); chưa có → tạo như kho
    làm tay. Mỗi sàn mỗi ngày mỗi hãng 1 biên bản (01/12: Shopee có 3890 SPX, 3891 GHN, 3892 VNPost)."""
    s = dict(SAN[k], hang=hang or SAN[k]["hang"])
    dd = now().strftime("%d/%m")
    sel = page.locator("select.form-select").first
    sel.wait_for(state="attached", timeout=20000)   # không có ô biên bản = trang chưa tải / hết phiên → lỗi, KHÔNG tạo
    # danh sách biên bản Nhanh tải SAU khi mở trang → chờ có option rồi mới tìm (tránh tưởng "chưa có" rồi tạo trùng)
    for _ in range(10):
        if sel.locator("option").count() > 1:
            break
        _cho(page, 1000)

    def tim():
        for o in sel.locator("option").all():
            t = (o.inner_text() or "").strip()
            if f" - {dd} - " in t and KHO_TEN in t and s["hang"] in t:
                return o.get_attribute("value"), t
        return None, ""
    v, t = tim()
    if not v:   # chưa thấy → chờ thêm rồi tìm lại 1 lần, tránh tạo TRÙNG biên bản khi danh sách tải chậm
        _cho(page, 4000)
        v, t = tim()
    if not v:
        # bấm Ô "+" (div.input-group-text) chứ không bấm icon <i>: chạy ẩn icon font cao 0–1px → Playwright coi là
        # không thấy, chờ 30s rồi lỗi (lượt 13h 01/12: mọi đơn Shopee kẹt ở đây vì Shopee chưa có biên bản hôm nay)
        nut = sel.locator("xpath=ancestor::div[contains(@class,'input-group')][1]").locator(
            "div.input-group-text.cursor-pointer", has=page.locator("i.ph-plus")).first
        nut.click(timeout=10000); _cho(page, 1500)
        # đúng bảng "Thêm biên bản" (04/12/2026: lượt 13h có popup khác che → .modal:visible.last là popup lạ, 11 kiện lỗi nth(1));
        # chờ đủ 3 ô chọn, lỗi thì đóng popup + mở lại 1 lần
        for lan in (1, 2):
            m = page.locator(".modal:visible", has_text="Thêm biên bản").last
            try:
                m.locator("select").nth(2).wait_for(state="attached", timeout=10000)
                break
            except Exception:
                if lan == 2: raise Dung("bảng Thêm biên bản không hiện đủ ô chọn (có popup lạ?)")
                page.keyboard.press("Escape"); _cho(page, 800)
                nut.click(timeout=10000); _cho(page, 1500)
        m.locator("input.fakeInput").first.click(); _cho(page, 800)
        page.locator(".dropOptions:visible .item", has_text=KHO_TEN).first.click(); _cho(page, 600)
        ss = m.locator("select")
        for i, nhan in enumerate((s["hang"], "Nhận HVC hoàn về", s["bb"])):
            _chon_o(ss.nth(i), nhan)
        m.locator("textarea").first.fill(f"NHẬP HÀNG HOÀN NGÀY {dd} (bot)")
        m.locator("button.btn-success").first.click(); _cho(page, 2500)
        page.reload(wait_until="domcontentloaded"); _cho(page, 3000)
        sel = page.locator("select.form-select").first
        v, t = tim()
        if not v:
            raise Dung(f"không tạo / không thấy biên bản {dd} {s['hang']}")
        log(f"✓ tạo biên bản {t}")
    sel.select_option(v); _cho(page, 800)
    log(f"✓ biên bản {t}")
    return t


def _ten_khop(ten_dong, ten_mon, sku):
    a = _bo_dau(ten_dong)
    cands = {_bo_dau(ten_mon), _bo_dau((NH.products().get(sku) or {}).get("ten"))} - {""}
    return a in cands   # khớp ĐÚNG tên (không khớp gần: "tee l" / "tee xl" dễ nhầm) — không khớp thì dừng, không đoán


def nhap_1(page, ma, d, log):
    """Quét 1 đơn sàn, điền SL, kiểm SL hoàn, Xác nhận. → mô tả."""
    b = page.locator("button.input-group-text.dropdown").first
    if "ID đơn hàng trên sàn TMĐT" not in (b.inner_text() or ""):
        b.click(); _cho(page, 500)
        b.locator("xpath=..").get_by_text("ID đơn hàng trên sàn TMĐT", exact=True).first.click(); _cho(page, 500)
    if page.locator("table", has_text="SL xuất").first.locator("tbody tr").count():
        raise Dung("khung quét còn dòng của đơn trước — không quét tiếp (tránh điền nhầm)")
    o = page.locator("input[placeholder='Nhập mã đơn hàng trên sàn TMĐT']").first
    o.fill(ma); o.press("Enter")
    bang = page.locator("table", has_text="SL xuất").first
    try:
        bang.locator("tbody tr").first.wait_for(timeout=15000)
    except Exception:
        raise Dung("Nhanh không ra đơn khi quét")
    _cho(page, 1500)
    dong = bang.locator("tbody tr").all()
    con = dict(d["mon"])
    for tr in dong:
        o_ = tr.locator("td").all()
        ten, xuat = (o_[1].inner_text() or "").strip(), int(re.sub(r"\D", "", o_[3].inner_text() or "0") or 0)
        if not tr.locator("input[type=number]").count():   # dòng QUÀ TẶNG: Nhanh không cho sửa SL, tự theo món chính (dò 02/12)
            qua = [s for s in con if s in d.get("qua", set())]
            g = next((s for s in qua if _ten_khop(ten, d["ten"][s], s)), qua[0] if len(qua) == 1 else None)
            if g:
                con.pop(g)
            continue
        sku = next((s for s in con if _ten_khop(ten, d["ten"][s], s)), None)
        ve = min(con.pop(sku), xuat) if sku else 0
        so = tr.locator("input[type=number]")
        so.nth(0).click(click_count=3); page.keyboard.type(str(xuat - ve), delay=60); page.keyboard.press("Tab"); _cho(page, 600)
        if d.get("trao") and ve:   # kiện tráo: món đáng lẽ về = MẤT (không cộng tồn), đền bù "Chưa khiếu nại" (CSKH khiếu nại)
            so.nth(1).click(click_count=3); page.keyboard.type(str(ve), delay=60); page.keyboard.press("Tab"); _cho(page, 600)
            db = tr.locator("select").last
            db.select_option(label=d.get("den_bu") or "Chưa khiếu nại"); _cho(page, 400)
            if (d.get("den_bu") or "Chưa khiếu nại") not in (db.locator("option:checked").inner_text() or ""):
                raise Dung(f"dòng \"{ten}\": chưa chọn được \"{d.get('den_bu') or 'Chưa khiếu nại'}\"")
        hoan = int(re.sub(r"\D", "", o_[6].inner_text() or "0") or 0)
        can = 0 if d.get("trao") else ve
        if hoan != can:
            raise Dung(f"dòng \"{ten}\": SL hoàn {hoan} ≠ {can}" + (" (tráo: phải 0, ghi SL mất)" if d.get("trao") else ""))
    if con:
        raise Dung("không khớp được món trên Nhanh: " + ", ".join(con))
    truoc = page.locator("table", has_text="Loại đơn").first.locator("tbody tr").count()
    page.locator("button.btn-success", has_text="Xác nhận").first.click()
    if d.get("trao"):   # đơn tráo (SL hoàn 0) không hiện ở bảng dưới → kiểm bằng đơn "<mã sàn>L" ở bước sau
        _cho(page, 4000)
    else:
        for _ in range(20):
            _cho(page, 800)
            if page.locator("table", has_text="Loại đơn").first.locator("tbody tr").count() > truoc:
                break
        else:
            raise Dung("bấm Xác nhận nhưng chưa thấy đơn trong \"Đơn hàng đã xác nhận hoàn\"")
    log(f"✓ {ma}: " + ", ".join(f"{s}×{n}" for s, n in d["mon"].items()))
    return ", ".join(f"{s}×{n}" for s, n in d["mon"].items())


def xuat_khac(page, xuat, ghi_chu, log):
    """Kho hàng › Xuất nhập kho › Thêm mới › Xuất kho (nhanh.vn/inventory/bill/export2; thử thật 01/12/2026: phiếu
    "Hóa đơn Xuất Khác #184617", dòng 318 TENEBRA-L, tồn 79 → 78; Lưu xong Nhanh chuyển inventory/bill/detail?id=…):
    Kho = KHO TỔNG Q2, Loại xuất hàng = "Khác", gõ SKU + Enter (thêm dòng SL 1) → sửa SL, Ghi chú = MVĐ kiện lỗi → Lưu.
    → ID phiếu xuất."""
    page.goto(f"https://nhanh.vn/inventory/bill/export2?businessId={NH.BIZ}", wait_until="domcontentloaded"); _cho(page, 3500)
    fk = page.locator("input.fakeInput:visible")
    fk.nth(0).click(); _cho(page, 800)
    page.locator(".dropOptions:visible .item", has_text=KHO_TEN).first.click(); _cho(page, 700)
    fk.nth(1).click(); _cho(page, 800)
    page.locator(".dropOptions:visible .item").filter(has_text=re.compile(r"^\s*Khác\s*$")).first.click(); _cho(page, 700)
    if (fk.nth(0).input_value() or "").strip() != KHO_TEN or (fk.nth(1).input_value() or "").strip() != "Khác":
        raise Dung("phiếu xuất: chưa chọn được Kho TỔNG Q2 / Loại \"Khác\"")
    tim = page.locator("input[placeholder='(F3) Tìm sản phẩm']").first
    bang = page.locator("table", has_text="Thành tiền").first
    for sku, n in xuat.items():
        tim.click(click_count=3); page.keyboard.type(sku, delay=40); page.keyboard.press("Enter"); _cho(page, 2000)   # như máy quét (thử thật 01/12)
        dong = bang.locator("tbody tr", has_text=sku)
        if dong.count() != 1:
            raise Dung(f"phiếu xuất: không thêm được đúng 1 dòng {sku}")
        if n != 1:
            o_sl = [i for i in dong.first.locator("input").all() if (i.input_value() or "").strip() == "1"]
            if len(o_sl) != 1:
                raise Dung(f"phiếu xuất: không thấy ô SL của {sku}")
            o_sl[0].click(click_count=3); page.keyboard.type(str(n), delay=60); page.keyboard.press("Tab"); _cho(page, 600)
    if bang.locator("tbody tr", has_text=re.compile("|".join(map(re.escape, xuat)))).count() != len(xuat):
        raise Dung("phiếu xuất: số dòng sản phẩm không khớp")
    gc = page.locator("textarea[placeholder='Ghi chú']").first
    gc.fill(ghi_chu[:250]); gc.click(); page.keyboard.press("End"); page.keyboard.type(" "); page.keyboard.press("Backspace")
    page.locator("button.btn-success", has_text="Lưu").first.click()
    for _ in range(20):
        _cho(page, 1000)
        if "export2" not in page.url:
            break
    else:
        raise Dung("phiếu xuất: bấm Lưu nhưng Nhanh chưa chuyển trang (phiếu CHƯA lưu)")
    m = re.search(r"[?&]id=(\d+)", page.url)
    bill = m.group(1) if m else "?"
    log(f"✓ xuất khác {bill}: " + ", ".join(f"{k}×{v}" for k, v in xuat.items()))
    return bill


def ghi_tru_ton(d, bill, k):
    """Phiếu xuất khác đã làm → sổ tru_ton (để tru_ton.py KHÔNG trừ lần 2) + sổ 11 · HÀNG KHÔNG BÁN."""
    try:
        import tru_ton as TT
        st = TT.st_doc()
        for r in d["rows"]:
            if "không nguyên" in str(r.get("Tình trạng") or "").lower():
                st[r["_id"]] = {"kq": "da_tru", "bill": bill, "luc": now().strftime("%Y-%m-%d %H:%M"), "boi": "hoan_tu_dong 13h"}
        TT.st_ghi(st)
        TT.ghi_so([TT.dong_so("Hoàn lỗi", s_, q, "205577", ", ".join(d.get("mvd_loi") or []), bill, "Bot kho 13h",
                              "nhập hoàn + xuất khác") for s_, q in d["xuat"].items()])
    except Exception as e:
        print("hoan_tu_dong: ghi sổ trừ tồn lỗi", e, flush=True)


KENH_URL = {"tiktok": ("tiktok", 48), "shopee": ("shopee", 42)}


def don_l_thanh_cong(page, k, ma, log):
    """Kiện tráo: Nhanh tạo đơn "<mã sàn>L" → Thao tác › Đổi trạng thái › Thành công (video 30/11: "trạng thái thành công
    là hoàn thành 1 đơn tráo hàng"). Đã Thành công thì thôi. → ID đơn L."""
    ten, kenh = KENH_URL[k]
    url = f"https://nhanh.vn/ecommerce/{ten}/order?shopOrderId={ma}L&saleChannels={kenh}&businessId={NH.BIZ}"
    the_ = None
    for _ in range(4):   # Nhanh tạo đơn L có thể chậm vài giây
        page.goto(url, wait_until="domcontentloaded"); _cho(page, 3000)
        page.get_by_role("button", name="Lọc").first.click(); _cho(page, 3500)
        the_ = page.locator("div", has_text=f"ID đơn sàn: {ma}L").last
        if the_.count():
            break
    if not the_ or not the_.count():
        raise Dung(f"đã Xác nhận nhưng chưa thấy đơn mất {ma}L trên Nhanh")
    txt = the_.inner_text() or ""
    m = re.search(r"\b(\d{8,10})\b", txt)
    id_l = m.group(1) if m else ""
    if "Thành công" in txt:
        log(f"✓ đơn {ma}L ({id_l}) đã Thành công"); return id_l
    the_.locator("input[type=checkbox]").first.check(); _cho(page, 500)
    page.get_by_text("Thao tác", exact=True).first.click(); _cho(page, 700)
    page.get_by_text("Đổi trạng thái", exact=True).first.click(); _cho(page, 1500)
    hop = page.locator(".modal:visible").last
    hop.locator("input").first.click(); _cho(page, 600)
    tim = hop.locator("input[type=search]:visible, input:visible").nth(1)
    try:
        tim.fill("Thành công"); _cho(page, 800)
    except Exception:
        pass
    page.get_by_text("Thành công", exact=True).last.click(); _cho(page, 600)
    hop.locator("button", has_text="Đổi trạng thái").first.click(); _cho(page, 3000)
    page.goto(url, wait_until="domcontentloaded"); _cho(page, 3000)
    page.get_by_role("button", name="Lọc").first.click(); _cho(page, 3500)
    if "Thành công" not in (page.locator("div", has_text=f"ID đơn sàn: {ma}L").last.inner_text() or ""):
        raise Dung(f"đã đổi trạng thái nhưng đơn {ma}L chưa thấy Thành công")
    log(f"✓ đơn {ma}L ({id_l}) → Thành công")
    return id_l


def lam(kq, log):
    """Mở Chrome ẩn (hồ sơ nhanh.py) → nhập từng sàn. → {ma_san: ("ok"|"loi", mô tả, biên bản)}."""
    import fcntl
    from playwright.sync_api import sync_playwright
    os.makedirs(ANH_D, exist_ok=True)
    out = {}
    lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_viewport_size({"width": 1500, "height": 1000})
        for k, ds in kq["san"].items():
            if not ds:
                continue
            url = f"https://nhanh.vn/ecommerce/manage/addreturn?businessId={NH.BIZ}&appId={SAN[k]['app']}"
            page.goto(url, wait_until="domcontentloaded"); _cho(page, 3500)
            if NH.het_phien(page):
                raise NH.CanDangNhap("Phiên Nhanh.vn hết hạn (Chrome của bot đang ở trang đăng nhập) — chủ shop gõ /dangnhapnhanh")
            dau, bb_loi = True, {}
            for ma, d in sorted(ds.items(), key=lambda x: hang_cua(x[1]["o"], k) != SAN[k]["hang"]):
                hang = hang_cua(d["o"], k)
                if hang in bb_loi:   # biên bản hãng này đã lỗi → không thử lại từng đơn (mỗi lần chờ ~10s)
                    out[ma] = ("loi", f"biên bản {hang}: {bb_loi[hang]}", "")
                    continue
                if not dau:   # Xác nhận xong khung quét VẪN giữ dòng đơn vừa nhập (thử thật 30/11) → tải lại trang mỗi đơn
                    page.goto(url, wait_until="domcontentloaded"); _cho(page, 3000)
                dau = False
                try:
                    bb = bien_ban(page, k, log, hang)
                except Exception as e:
                    bb_loi[hang] = str(e)[:150]
                    out[ma] = ("loi", f"biên bản {hang}: {bb_loi[hang]}", "")
                    continue
                try:
                    mo_ta = nhap_1(page, ma, d, log)
                    if d.get("trao"):
                        mo_ta = f"TRÁO · SL mất {mo_ta} · {d.get('den_bu') or 'Chưa khiếu nại'} · đơn {ma}L " + (don_l_thanh_cong(page, k, ma, log) or "") + " Thành công"
                    if d.get("xuat"):   # hàng LỖI: đã nhập hoàn → xuất khác ngay (ghi chú MVĐ kiện lỗi)
                        mvd = ", ".join(d.get("mvd_loi") or [])
                        try:
                            bill = xuat_khac(page, d["xuat"], f"{mvd} - hàng hoàn LỖI · đơn {ma} · bot 13h", log)
                            ghi_tru_ton(d, bill, k)
                            mo_ta = f"LỖI · nhập hoàn {mo_ta} + xuất khác phiếu {bill} (ghi chú {mvd})"
                        except Exception as e:
                            out[ma] = ("loi", f"ĐÃ nhập hoàn nhưng CHƯA xuất khác món lỗi ({e}) → kho xuất khác tay, ghi chú {mvd}", bb)
                            try:
                                page.goto(url, wait_until="domcontentloaded"); _cho(page, 3000)
                                bien_ban(page, k, log, hang)
                            except Exception:
                                pass
                            continue
                        page.goto(url, wait_until="domcontentloaded"); _cho(page, 3000)   # về lại trang nhập hoàn
                        bien_ban(page, k, log, hang)
                    out[ma] = ("ok", mo_ta, bb)
                except Exception as e:
                    out[ma] = ("loi", str(e)[:200], bb)
                    try:
                        page.screenshot(path=os.path.join(ANH_D, f"{now():%m%d}-{ma}.png"), full_page=True)
                    except Exception:
                        pass
    finally:
        for f in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                f()
            except Exception:
                pass
        fcntl.flock(lockf, fcntl.LOCK_UN); lockf.close()
    return out


LAM = lam   # sân thử thay bằng hàm giả


def xuat_rieng(xuat, ghi_chu):
    """Phiếu Xuất khác riêng (ngoài trang nhập hoàn) — kiện ĐỔI hàng bị lỗi sau khi bot tạo đơn về. → ID phiếu."""
    import fcntl
    from playwright.sync_api import sync_playwright
    lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_viewport_size({"width": 1500, "height": 1000})
        return xuat_khac(page, xuat, ghi_chu, lambda s_: print("hoan_tu_dong", s_, flush=True))
    finally:
        for f in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                f()
            except Exception:
                pass
        fcntl.flock(lockf, fcntl.LOCK_UN); lockf.close()


XUAT_RIENG = xuat_rieng      # sân thử thay bằng hàm giả
GAN_DUNG = NH.don_gan_dung


def doi_hang(kq, send):
    """Kiện đổi hàng → việc đơn về (don_ve): đơn gốc chỉ 1 món thì biết chắc món khách trả, nhiều món → kho làm."""
    import don_ve as DV
    out = []
    for x in kq["doi"]:
        r, o = x["r"], x["o"]
        if not o.get("goc_doi") and str(r.get("MVĐ") or "").endswith("-001"):   # tem -001 = kiện của ĐƠN ĐI ĐỔI
            out.append(("tay", r.get("MVĐ"), f"đơn đổi: đơn {o.get('id')} là đơn đi đổi nhưng bot không đọc được mã đơn gốc "
                                             "(ghi chú nội bộ phải bắt đầu \"<mã gốc>-Đổi hàng\") → kho làm /dondoi_ve"))
            continue
        goc = NH.don_theo_ma(o["goc_doi"]) if o.get("goc_doi") else o
        goc_sua = None
        if not goc and o.get("goc_doi"):   # CS gõ nhầm mã gốc trong ghi chú (02/12: "2611205509K8FV" = 261120S509K8FV)
            goc = GAN_DUNG(o["goc_doi"])
            goc_sua = (goc or {}).get("ma_san") or (goc or {}).get("id")
        sp = (goc or {}).get("sp") or []
        kho = mon_kien(r)[0] if "kho ghi" in str(r.get("Sản phẩm") or "").partition("‖")[2] else []
        if kho:   # 03/12/2026: kho trả lời thẻ /hoan "đơn về <món>" (tra_loi_hoan.py) → dùng đúng món kho ghi
            co = {_sku(x.get("ma")) for x in sp}
            if len(kho) != 1 or kho[0][1] != 1:
                out.append(("tay", r.get("MVĐ"), "đơn đổi: kho ghi nhiều món / nhiều cái → kho làm /dondoi_ve"))
                continue
            if co and _sku_gan(kho[0][0], co) not in co:
                out.append(("tay", r.get("MVĐ"), f"đơn đổi: kho ghi đơn về {kho[0][0]} nhưng đơn gốc gồm {', '.join(sorted(co))} "
                                                 "→ kho kiểm lại rồi làm /dondoi_ve"))
                continue
            sku = _sku_gan(kho[0][0], co) if co else kho[0][0]
        elif len(sp) != 1:
            out.append(("tay", r.get("MVĐ"), "đơn đổi: đơn gốc nhiều món / chưa thấy đơn gốc → kho trả lời thẻ /hoan "
                                             "\"đơn về <mẫu-size>\" hoặc làm /dondoi_ve"))
            continue
        else:
            sku = sp[0]["ma"]
        loi = "không nguyên" in str(r.get("Tình trạng") or "").lower()   # chủ shop 02/12: đổi + lỗi → đơn về rồi xuất khác
        g, ly = DV.kiem(r.get("MVĐ"), sku, 1, goc_sua=goc_sua, cho_loi=loi)
        if ly:
            out.append(("tay", r.get("MVĐ"), "đơn đổi: " + re.sub(r"<[^>]+>", "", ly)))
            continue
        if not send:
            out.append(("doi", r.get("MVĐ"), f"sẽ tạo đơn về từ đơn {g['id']} ({g['_sku']})"))
            continue
        st = DV.st_doc()
        vid = "DV-" + now().strftime("%d%m%H%M") + f"-{len(st) + 1}"
        v = {"id": vid, "ma": r.get("MVĐ"), "ma_san": g["ma_san"], "id_goc": g["id"], "sku": g["_sku"], "sl": 1, "ghi": g["_ghi"],
             "id_di": g["_di"], "sp_goc": g.get("sp") or [], "tid": "", "chat": str(TK.E.get("CHAT_ID") or ""), "nguoi": "bot 13h",
             "luc": now().strftime("%Y-%m-%d %H:%M"), "tt": "chay", "luu_that": DV.bat()}
        st[vid] = v; DV.st_ghi(st)
        DV.chay(vid)
        v = DV.st_doc().get(vid) or v
        them = ""
        if loi and v.get("tt") in ("luu", "xong") and v.get("id_ve"):
            try:
                bill = XUAT_RIENG({g["_sku"]: 1}, f"{r.get('MVĐ')} - hàng hoàn LỖI · đổi hàng đơn {g['ma_san'] or g['id']} · đơn về {v['id_ve']} · bot 13h")
                them = f" + xuất khác phiếu {bill} (món lỗi)"
            except Exception as e:
                out.append(("tay", r.get("MVĐ"), f"đơn đổi LỖI: đã tạo đơn về {v['id_ve']} nhưng CHƯA xuất khác ({str(e)[:100]}) → kho xuất khác tay"))
                continue
        out.append(("doi", r.get("MVĐ"), f"đơn về: {DV.TT_TEN.get(v.get('tt'), v.get('tt'))}" + (f" {v.get('id_ve')}" if v.get("id_ve") else "")
                    + (f" · mã gốc sửa {goc_sua}" if goc_sua else "") + them))
    return out


def chay(send=False, ngay=None):
    if not bat():
        print("hoan_tu_dong: đang tắt (canh_bao.json nhap_hoan_tu_dong=false)"); return
    if send:   # tem chưa ra đơn → tra sàn; đơn ngoài 14 ngày → tra thẳng Nhanh (chủ shop 02/12/2026: tự động hoá hết)
        try:
            for l_ in chuan_bi(ngay):
                print("hoan_tu_dong:", l_, flush=True)
        except Exception as e:
            print("hoan_tu_dong: chuẩn bị (tra tem / tra đơn) lỗi", str(e)[:200], flush=True)
    kq = phan_loai(ngay)
    n = sum(len(v) for v in kq["san"].values())
    log = lambda s: print("hoan_tu_dong", s, flush=True)  # noqa: E731
    het = ""
    try:
        ket = LAM(kq, log) if (send and n) else {ma: ("se", ", ".join(f"{s}×{q}" for s, q in d["mon"].items()), "")
                                                    for k in kq["san"] for ma, d in kq["san"][k].items()}
    except NH.CanDangNhap as e:   # hết phiên Nhanh: không đơn nào làm được → 1 dòng rõ ràng + nhắn chủ shop
        het = str(e)
        ket = {ma: ("loi", "chưa làm: phiên Nhanh hết hạn", "") for k in kq["san"] for ma in kq["san"][k]}
        try:
            NH.bao_loi(het)
        except Exception:
            pass
    if het:
        doi = [("tay", x["r"].get("MVĐ"), "đơn đổi: chưa làm — phiên Nhanh hết hạn") for x in kq["doi"]]
    else:
        doi = doi_hang(kq, send) if kq["doi"] else []
    # ghi bảng 09
    if send:
        try:   # bổ sung cột còn thiếu ở sheet thật (VD "Đơn về Nhanh") trước khi ghi — setup chỉ THÊM cột, không xoá/sửa
            TK.setup()
        except Exception as e:
            print("hoan_tu_dong: bổ sung cột 09 lỗi", e, flush=True)
        for k in kq["san"]:
            for ma, d in kq["san"][k].items():
                if ket.get(ma, ("",))[0] == "ok":
                    for r in d["rows"]:
                        try:
                            TG.kho("update", table=TG.sname(TK.HOAN), id=r["_id"],
                                   fields={COT: f"✅ {now():%d/%m %H:%M} · bot {'nhập TRÁO (SL mất)' if d.get('trao') else ('nhập hoàn + xuất khác (LỖI)' if d.get('xuat') else 'nhập hoàn kho')} 13h · {ket[ma][2]}",
                                           COT_TT: "HOÀN THÀNH"})
                        except Exception as e:
                            print("hoan_tu_dong: ghi 09 lỗi", e)
        TG._CACHE.pop(TG.sname(TK.HOAN), None)
    # báo nhóm Kho
    import khung as KH
    la_trao = {ma for k in kq["san"] for ma, d in kq["san"][k].items() if d.get("trao")}
    la_loi = {ma for k in kq["san"] for ma, d in kq["san"][k].items() if d.get("xuat")}
    for ma in la_trao:
        if ket.get(ma, ("",))[0] == "se":
            ket[ma] = ("se", "TRÁO · SL mất " + ket[ma][1] + " · Chưa khiếu nại · đơn …L → Thành công", "")
    ok = [(ma, v) for ma, v in ket.items() if v[0] in ("ok", "se")]
    loi = [(ma, v) for ma, v in ket.items() if v[0] == "loi"] + [(m, ("loi", l, "")) for m, l in kq["tay"]] + \
          [(m, ("loi", l, "")) for t, m, l in doi if t == "tay"]
    ngay_ = f"{kq['ngay'][8:10]}/{kq['ngay'][5:7]}"
    L = []
    if het:
        L += ["", "<b>⛔ CHƯA LÀM ĐƠN NÀO: phiên Nhanh của bot hết hạn</b> (Chrome của bot đang ở trang đăng nhập). "
                  "Chủ shop gõ <b>/dangnhapnhanh</b> khi ngồi máy chủ, đăng nhập xong thì chạy lại "
                  + (f"<code>python3 tools/hoan_tu_dong.py chay --send</code> (mọi kiện kho đã báo)." if kq.get("tat_ca") else
                   f"<code>python3 tools/hoan_tu_dong.py chay --send {kq['ngay']}</code> (kiện ngày {ngay_}).")]
    if ok:
        L += ["", f"<b>{'Đã làm' if send else 'Sẽ làm'} trên Nhanh ({len(ok)} đơn):</b>"] + \
             [f"• {esc(ma)} · {esc(v[1])}" for ma, v in ok[:30]]
    if [x for x in doi if x[0] == "doi"]:
        L += ["", "<b>Đơn đổi hàng:</b>"] + [f"• {esc(m)} · {esc(l)}" for t, m, l in doi if t == "doi"]
    if kq["xau"]:
        L += ["", f"<b>Để nguyên, KHÔNG nhập ({len(kq['xau'])} kiện):</b>"] + \
             [f"• {esc(m)} · {esc(l)}" for m, l in kq["xau"][:30]]
    if loi:
        L += ["", f"<b>⚠️ Kho làm tay ({len(loi)}):</b>"] + [f"• {esc(m)} · {esc(v[1])}" for m, v in loi[:30]]
    if not (ok or kq["xau"] or loi or doi):
        print("hoan_tu_dong: không có kiện nào " + ("kho đã báo" if kq.get("tat_ca") else f"ngày {ngay_}") + " cần nhập"); return
    t = KH.the(f"Nhập hoàn kho tự động · {'mọi kiện kho đã báo tới ' + now().strftime('%H:%M %d/%m') if kq.get('tat_ca') else 'kiện ngày ' + ngay_}", None,
               f"{len([1 for m, _ in ok if m not in la_trao | la_loi])} đơn nguyên vẹn {'đã' if send else 'sẽ'} nhập hoàn"
               + (f", {len([1 for m, _ in ok if m in la_loi])} đơn lỗi {'đã' if send else 'sẽ'} nhập hoàn + xuất khác" if la_loi else "")
               + (f", {len([1 for m, _ in ok if m in la_trao])} đơn tráo {'đã' if send else 'sẽ'} ghi SL mất" if la_trao else "")
               + " trên Nhanh"
               + (f", {len(loi)} cần kho làm tay" if loi else ""),
               (["Kiện thiếu: để nguyên, khiếu nại theo ticket HHV"]
                + (["Kiện LỖI: bot đã nhập hoàn rồi xuất khác món lỗi (ghi chú MVĐ)"] if la_loi else [])
                + (["Kiện TRÁO: bot đã ghi SL mất trên Nhanh — CSKH khiếu nại trên sàn"] if la_trao else [])
                + (["Mục ⚠️: nhập tay theo SOP mục A"] if loi else [])),
               "Bot / Kho", icon="📥", them=L)
    print(re.sub(r"<[^>]+>", "", t))
    if send and TK.E.get("CHAT_ID"):
        TK.tsend(TK.E["CHAT_ID"], t)


if __name__ == "__main__":
    import lark as Lk
    a = sys.argv[1:] or ["help"]
    TK.init(Lk.load_env(), start_worker=False)
    if a[0] == "xem":
        chay(False, a[1] if len(a) > 1 else None)
    elif a[0] == "chay":
        chay("--send" in a, next((x for x in a[1:] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x)), None))
    else:
        print(__doc__)
