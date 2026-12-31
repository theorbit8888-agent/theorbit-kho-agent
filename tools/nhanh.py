#!/usr/bin/env python3
"""Đọc Nhanh.vn qua trình duyệt trên máy (không cần API): đơn TikTok, Shopee, đơn ngoài sàn, tồn từng SKU.

Dùng 1 hồ sơ Chrome RIÊNG (~/orbit-runtime/nhanh-chrome), không đụng Chrome đang dùng. Chủ shop đăng nhập 1 lần:
  .venv/bin/python tools/nhanh.py login     # mở cửa sổ Chrome, người tự đăng nhập Nhanh, xong tự đóng
Đồng bộ (launchd vn.theorbit.kho-agent.nhanh, 30 phút/lần 7h–23h, chạy ẩn):
  .venv/bin/python tools/nhanh.py sync      # ghi logs/nhanh/products.json + orders.json
Các module khác chỉ ĐỌC file cache (hàm products(), orders(), don_theo_ma()) nên không tranh nhau trình duyệt.
Gọi đúng các đường web Nhanh dùng (POST /order/manage/index, /ecommerce/{tiktok,shopee}/order, /product/item/index)
bằng fetch trong trang đã đăng nhập (cookie + Npos-Csrf-Token-V1). Hết phiên → nhắn chủ shop đăng nhập lại.
"""
import fcntl, json, os, sys, time
from datetime import datetime, timedelta

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PROFILE = os.path.expanduser("~/orbit-runtime/nhanh-chrome")
CACHE = os.path.join(ROOT, "logs", "nhanh")
BIZ = os.environ.get("NHANH_BUSINESS_ID", "199869")
KENH = {"tiktok": "/ecommerce/tiktok/order", "shopee": "/ecommerce/shopee/order", "ngoai": "/order/manage/index"}
TEN_KENH = {"tiktok": "TikTok", "shopee": "Shopee", "ngoai": "Ngoài sàn"}
HOAN_ST = {61, 71, 72, 74}          # Thất bại, Đang hoàn, Đã hoàn, Xác nhận hoàn
CHUA_GUI_ST = {54, 56, 57, 42}      # Mới, Đã xác nhận, Chờ xác nhận, Đang đóng gói
JS = """async ([path, params]) => {
  const csrf = decodeURIComponent((document.cookie.match(/Npos-Csrf-Token-V1=([^;]+)/) || [])[1] || '');
  const r = await fetch(path + '?businessId=' + params.businessId, {method: 'POST', headers: {'Npos-Csrf-Token-V1': csrf,
    'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded'}, body: new URLSearchParams(params)});
  return await r.text();
}"""


class CanDangNhap(Exception):
    pass


# ======================= trình duyệt =======================

CDP = os.environ.get("NHANH_CDP", "http://127.0.0.1:9333")


class _NoiSan:
    """Bọc context của Chrome chạy sẵn (chủ shop tự đăng nhập, qua được 'xác minh con người'): close() không đóng Chrome."""
    def __init__(self, ctx):
        self._c = ctx

    def __getattr__(self, k):
        return getattr(self._c, k)

    def close(self):
        pass


def _cdp_san(pw):
    """Chrome thường mở bằng tools/chrome_bot.sh (cổng 9333, hồ sơ riêng của bot) → nối vào đó. Không có thì None."""
    try:
        import urllib.request
        urllib.request.urlopen(CDP + "/json/version", timeout=6).read()
    except Exception:
        return None
    import cdp_kiem
    cdp_kiem.kiem(CDP)   # tab treo: đóng nếu là tab bot, không thì báo rõ tên trang (TabTreo)
    try:
        return _NoiSan(pw.chromium.connect_over_cdp(CDP, timeout=60000).contexts[0])
    except Exception:
        return None


def _profile_dang_giu():
    """SingletonLock của hồ sơ trỏ tới 'host-pid'. Trả pid nếu tiến trình còn sống; khoá mồ côi (pid chết) thì xoá và trả None."""
    lk = os.path.join(PROFILE, "SingletonLock")
    try:
        pid = int(os.readlink(lk).rsplit("-", 1)[1])
    except Exception:
        return None
    try:
        os.kill(pid, 0)
        return pid
    except ProcessLookupError:
        for n in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
            try:
                os.unlink(os.path.join(PROFILE, n))
            except OSError:
                pass
        return None
    except PermissionError:
        return pid


def _ctx(pw, headless):
    c = _cdp_san(pw)
    for _ in range(5):   # 30/12: job khieunai 10:00 29/12 thấy cổng 9333 chậm 2s → tự mở Chrome thứ 2 trên cùng hồ sơ → SingletonLock chết. Chrome kho còn sống thì chờ, không mở thêm.
        if c is not None or not _profile_dang_giu():
            break
        time.sleep(6)
        c = _cdp_san(pw)
    if c is None and _profile_dang_giu():
        raise RuntimeError("Chrome kho đang giữ hồ sơ nhanh-chrome nhưng cổng 9333 không trả lời — không mở Chrome thứ 2")
    if c is not None:   # 03/12/2026: Chrome do Playwright mở bị Nhanh chặn "xác minh con người" → dùng Chrome thường chạy sẵn
        return c
    os.makedirs(PROFILE, exist_ok=True)
    return pw.chromium.launch_persistent_context(
        PROFILE, executable_path=os.path.expanduser("~/orbit-runtime/kho-chrome/Chrome Kho.app/Contents/MacOS/Google Chrome"), headless=headless, locale="vi-VN", viewport={"width": 1400, "height": 900},
        args=["--disable-blink-features=AutomationControlled"])


def login(timeout=1800):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = _ctx(pw, headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://nhanh.vn/login")
        print("Mở cửa sổ Chrome riêng: đăng nhập Nhanh.vn (chọn đúng doanh nghiệp The ORBIT). Xong cửa sổ tự đóng.",
              flush=True)
        t0 = time.time()
        while time.time() - t0 < timeout:
            time.sleep(3)
            try:
                if dang_nhap_ok(page):
                    print("✅ Đã đăng nhập Nhanh.vn — phiên lưu trong hồ sơ riêng.", flush=True)
                    time.sleep(2)
                    ctx.close()
                    import subprocess  # bật lịch đọc Nhanh 30 phút/lần (plist do install_launchd.sh tạo sẵn)
                    pl = os.path.expanduser("~/Library/LaunchAgents/vn.theorbit.kho-agent.nhanh.plist")
                    if os.path.exists(pl):
                        subprocess.run(["launchctl", "unload", pl], capture_output=True)
                        subprocess.run(["launchctl", "load", pl], capture_output=True)
                    return True
            except Exception:
                pass
        ctx.close()
        print("Hết giờ chờ đăng nhập.", flush=True)
        return False


def dang_nhap_ok(page):
    ck = {c["name"]: c["value"] for c in page.context.cookies("https://nhanh.vn")}
    return bool(ck.get("Npos-Csrf-Token-V1")) and ck.get("isSignin") in ("1", "true") and "/login" not in page.url


def het_phien(page):
    """Trang đang mở là trang đăng nhập Nhanh (hết phiên)? Không chỉ dựa vào URL "/login": 13h 01/12/2026 Chrome của bot
    ở trang đăng nhập (có "Xác minh bạn là con người") URL khác → bot tưởng còn phiên, báo lỗi biên bản cho 23 đơn."""
    try:
        if "/login" in page.url or not dang_nhap_ok(page):
            return True
        return page.locator("input[type=password]:visible").count() > 0
    except Exception:
        return False


class Phien:
    """Mở Chrome ẩn với hồ sơ riêng, gọi đường web Nhanh. Dùng: with Phien() as p: p.call(...)"""

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        os.makedirs(CACHE, exist_ok=True)
        self.lockf = open(os.path.join(CACHE, ".lock"), "w")
        fcntl.flock(self.lockf, fcntl.LOCK_EX)
        self.pw = sync_playwright().start()
        self.ctx = _ctx(self.pw, headless=True)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.goto(f"https://nhanh.vn/product/item/index?businessId={BIZ}", wait_until="domcontentloaded")
        time.sleep(2)
        if "/login" in self.page.url or not dang_nhap_ok(self.page):
            self.__exit__(None, None, None)
            raise CanDangNhap("Phiên Nhanh.vn hết hạn — cần đăng nhập lại")
        return self

    def call(self, path, **params):
        params = {"businessId": BIZ, **{k: str(v) for k, v in params.items()}}
        for lan in range(3):
            txt = self.page.evaluate(JS, [path, params])
            try:
                j = json.loads(txt)
            except ValueError:
                if "login" in txt[:500].lower():
                    raise CanDangNhap("Nhanh trả về trang đăng nhập")
                time.sleep(2); continue
            if j.get("code") == 1:
                return j.get("data") or {}
            time.sleep(2)
        raise RuntimeError(f"Nhanh lỗi {path}: {str(j)[:200]}")

    def pages(self, path, max_pages=80, **params):
        out, p, tong = [], 1, 1
        while p <= tong and p <= max_pages:
            d = self.call(path, page=p, **params)
            out += d.get("result") or []
            tong = int(d.get("totalPages") or 1)
            p += 1
            time.sleep(0.4)
        return out

    def __exit__(self, *a):
        for f in (lambda: self.ctx.close(), lambda: self.pw.stop()):
            try:
                f()
            except Exception:
                pass
        try:
            fcntl.flock(self.lockf, fcntl.LOCK_UN); self.lockf.close()
        except Exception:
            pass


# ======================= đồng bộ =======================

NHAN_DI_DOI = "Đơn đi_Đổi"


def doi_hang(o):
    """Thông tin đổi hàng của 1 đơn (web Nhanh hoặc Open API) — chỉ lưu MÃ, không lưu ghi chú/khách:
    nhan = tên nhãn; goc_doi = mã đơn sàn gốc nếu là ĐƠN ĐI ĐỔI (CS ghi đầu ghi chú nội bộ "<mã gốc>-Đổi hàng …");
    tra_tu = ID đơn gốc nếu là ĐƠN VỀ / đơn trả (info.idReturn). Dò trên Nhanh thật 30/11/2026 (đơn 892257973 / 895172531)."""
    import re
    i = o.get("info") or o
    nhan = [str(t.get("name") or "") for t in (o.get("tags") or []) if isinstance(t, dict)]
    ghi = str(i.get("privateDescription") or "")
    # mã gốc: mã đơn sàn HOẶC ID đơn Nhanh 9 số (đơn web/Facebook, VD "890311648-Đổi hàng"). 01/12/2026 trước đây đòi
    # >= 10 ký tự nên bỏ sót → bot lấy nhầm đơn đi đổi làm đơn gốc
    m = re.match(r"\s*([0-9A-Z]{8,20})\s*-\s*[ĐD][oổ]i\s*h[aà]ng", ghi, re.I)
    goc = m.group(1).upper() if m and (NHAN_DI_DOI in nhan or not nhan) else ""
    tra = str(i.get("idReturn") or i.get("returnFromId") or "")
    return {"nhan": nhan, "goc_doi": goc, "tra_tu": "" if tra in ("", "0") else tra}


def gon_don(o, kenh):
    i, c, ch = o.get("info") or {}, o.get("carrier") or {}, o.get("channel") or {}
    return {**doi_hang(o), "id": str(i.get("id")), "kenh": kenh, "ma_san": str(ch.get("apiOrderId") or ""),
            "mvd": str(c.get("carrierCode") or ""), "dvvc": c.get("name") or "", "st": i.get("status"),
            "st_ten": i.get("statusName") or "", "tao": i.get("createdDateTime") or "",
            "cap_nhat": i.get("updatedDateTime") or "", "gui_dvvc": c.get("sendCarrierDate") or "",
            "kho": (o.get("depot") or {}).get("name") or "",
            "sp": [{"ma": p.get("code"), "sl": p.get("quantity")} for p in (o.get("products") or [])],
            # quà tặng kèm (VD COMBO RANDOM BOX): Nhanh để ở "gifts", không ở "products" — kiện trả về có cả quà (dò 02/12/2026)
            "qua": [{"ma": g.get("code"), "sl": g.get("quantity")} for g in (o.get("gifts") or []) if g.get("code")]}


# ---- tra thẳng 1 đơn trên Nhanh (không giới hạn ngày) ------------------------------------------------------------
# Cache orders.json chỉ có đơn 14 ngày, mà kiện hoàn hay về đơn 20–45 ngày trước (02/12/2026: nhiều đơn tạo 19/10–10/11) →
# trước đây bot báo "Nhanh chưa thấy đơn" rồi đẩy kho làm tay. Dò 02/12: POST /ecommerce/{tiktok,shopee}/order nhận
# shopOrderId=<mã sàn>, /order/manage/index nhận id=<ID Nhanh>, mọi kênh nhận carrierCode=<MVĐ> — không cần ngày.
_NHAM = {"5": "S", "S": "5", "0": "O", "O": "0", "1": "I", "I": "1", "8": "B", "B": "8", "2": "Z", "Z": "2"}


def _cac_truy_van(ma):
    import re
    k = str(ma or "").strip().lstrip("#")
    if not k:
        return []
    q = []
    if re.fullmatch(r"[0-9A-Za-z]{12,20}", k) and not re.fullmatch(r"\d{8,10}", k):
        q += [("tiktok", "shopOrderId", k.upper()), ("shopee", "shopOrderId", k.upper())]
    if re.fullmatch(r"\d{8,10}", k):
        q += [("ngoai", "id", k), ("tiktok", "id", k), ("shopee", "id", k)]
    q += [(kn, "carrierCode", re.sub(r"-\d{3}$", "", k).upper()) for kn in ("ngoai", "tiktok", "shopee")]
    return q


def bo_sung_don(mas, phien=None):
    """Mã đơn sàn / ID Nhanh / MVĐ mà cache chưa có → tra thẳng Nhanh, ghi THÊM vào orders.json (kèm đơn gốc của đơn đi đổi).
    → số đơn mới ghi. Lỗi / hết phiên → 0 (không làm hỏng lượt chạy)."""
    can = [m for m in dict.fromkeys(str(x or "").strip() for x in mas) if m and not don_theo_ma(m)]
    if not can:
        return 0
    dons, moi = orders(), 0

    def tra(p, m):
        nonlocal moi
        for kn, k, v in _cac_truy_van(m):
            try:
                d = p.call(KENH[kn], page=1, **{k: v})
            except Exception:
                continue
            ra = d.get("result") or []
            if len(ra) == 1:
                g = gon_don(ra[0], kn)
                if g["id"] not in dons:
                    dons[g["id"]] = g; moi += 1
                return g
        return None
    try:
        p = phien or Phien().__enter__()
        try:
            for m in can:
                g = tra(p, m)
                if g and g.get("goc_doi") and not any(g["goc_doi"].lower() in (o["ma_san"].lower(), o["id"]) for o in dons.values()):
                    tra(p, g["goc_doi"])
        finally:
            if phien is None:
                p.__exit__(None, None, None)
    except Exception as e:
        print("nhanh: tra thẳng đơn lỗi", e, flush=True)
    if moi:
        _ghi("orders.json", dons)
    return moi


def don_gan_dung(ma, sku=None, phien=None):
    """Mã đơn gốc CS gõ sai 1 ký tự dễ nhầm trong ghi chú đơn đi đổi (02/12/2026: "2611205509K8FV" đúng là "261120S509K8FV")
    → thử thay từng ký tự 5↔S, 0↔O, 1↔I, 8↔B, 2↔Z; chỉ nhận khi ra ĐÚNG 1 đơn (và có SKU khách trả nếu đưa). → đơn | None."""
    k = str(ma or "").strip().upper()
    bien = [k[:i] + _NHAM[c] + k[i + 1:] for i, c in enumerate(k) if c in _NHAM]
    if not bien:
        return None
    bo_sung_don(bien, phien)
    ra = [o for o in (don_theo_ma(b) for b in bien) if o]
    if sku:
        ra = [o for o in ra if any(str(p.get("ma") or "").upper() == str(sku).upper() for p in (o.get("sp") or []))]
    ra = list({o["id"]: o for o in ra}.values())
    return ra[0] if len(ra) == 1 else None


def sync(ngay=14):
    d0 = (datetime.now() - timedelta(days=ngay)).strftime("%Y-%m-%d")
    d1 = datetime.now().strftime("%Y-%m-%d")
    with Phien() as p:
        sps = p.pages("/product/item/index", max_pages=60)
        prods = {x["code"]: {"ten": x.get("name"), "ton": x.get("remain"), "trong_kho": x.get("remainInDepot"),
                             "co_the_ban": x.get("available"), "dang_giao": x.get("shipping"),
                             "giu": x.get("holding"), "loi": x.get("damaged")}
                 for x in sps if x.get("code") and not x.get("childCount")}
        dons = {}
        for k, path in KENH.items():
            for o in p.pages(path, max_pages=80, fromDate=d0, toDate=d1):
                g = gon_don(o, k)
                dons[g["id"]] = g
    meta = _doc("meta.json") or {}
    meta.setdefault("bat_dau", datetime.now().strftime("%Y-%m-%d %H:%M"))
    meta.update(dong_bo=datetime.now().strftime("%Y-%m-%d %H:%M"), so_sp=len(prods), so_don=len(dons), loi="")
    _ghi("products.json", prods); _ghi("orders.json", dons); _ghi("meta.json", meta)
    return meta


def _ghi(name, obj):
    os.makedirs(CACHE, exist_ok=True)
    tmp = os.path.join(CACHE, name + ".tmp")
    json.dump(obj, open(tmp, "w"), ensure_ascii=False)
    os.replace(tmp, os.path.join(CACHE, name))


def _doc(name):
    try:
        return json.load(open(os.path.join(CACHE, name)))
    except (FileNotFoundError, ValueError):
        return None


def nhap(thu_muc="~/Downloads"):
    """Nhận file orbit-nhanh-sync-*.json do nhanh_sync.js tải về (đọc từ Chrome đang đăng nhập của chủ shop),
    ghi vào cache, xoá file tải về. Trả meta hoặc None nếu không có file."""
    import glob
    fs = sorted(glob.glob(os.path.join(os.path.expanduser(thu_muc), "orbit-nhanh-sync-*.json")), key=os.path.getmtime)
    if not fs:
        return None
    d = json.load(open(fs[-1]))
    for f in fs:
        os.remove(f)
    m = _doc("meta.json") or {}
    m.setdefault("bat_dau", d["dong_bo"])
    m.update(dong_bo=d["dong_bo"], so_sp=len(d["products"]), so_don=len(d["orders"]), loi="", nguon="chrome")
    _ghi("products.json", d["products"]); _ghi("orders.json", d["orders"]); _ghi("meta.json", m)
    return m


# ======================= đọc cache (module khác dùng) =======================

def meta():
    return _doc("meta.json") or {}


def products():
    return _doc("products.json") or {}


def orders():
    return _doc("orders.json") or {}


def con_moi(phut=120):
    m = meta()
    try:
        return (datetime.now() - datetime.strptime(m["dong_bo"], "%Y-%m-%d %H:%M")).total_seconds() < phut * 60
    except (KeyError, ValueError):
        return False


def don_theo_ma(ma):
    """Tìm đơn theo MVĐ / mã đơn sàn / ID Nhanh. Mã tem hoàn (khác MVĐ gửi) → đơn gốc qua sổ logs/ma_hoan.json."""
    k = chuan_ma(ma)
    for kk in (k, goc_hoan(k).lower()):
        for o in orders().values():
            if kk and kk in (o["mvd"].lower(), o["ma_san"].lower(), o["id"]):
                return o
    return None


# ---- mã tem HOÀN → đơn gốc -------------------------------------------------------------------------------------
# Khách trả hàng: ĐVVC dán tem hoàn MỚI (TikTok 854…, Shopee SPXVN0… 17 số) ≠ MVĐ lúc gửi → kho quét /hoan bằng tem này.
# Tác vụ lịch 8h30/15h30 tra mã đó trên trang Trả hàng của sàn (ô tìm kiếm "Mã vận đơn trả hàng", chỉ đọc) → ghi sổ.
# JT hoàn đơn ngoài sàn dán tem "<MVĐ>-001" → bỏ đuôi.
MA_HOAN_F = os.path.join(ROOT, "logs", "ma_hoan.json")


def chuan_ma(ma):
    import re
    return re.sub(r"-\d{3}$", "", str(ma or "").strip().lower().lstrip("#"))


def ma_hoan():
    try:
        return json.load(open(MA_HOAN_F, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def goc_hoan(ma):
    """Mã tem hoàn → mã đơn sàn gốc ('' nếu chưa tra được)."""
    return (ma_hoan().get(chuan_ma(ma)) or {}).get("ma_san", "")


def ghi_ma_hoan(cap, kenh):
    """cap = {mã tem hoàn: mã đơn sàn}. Chỉ ghi khi ra đúng 1 đơn. Trả số mã mới ghi."""
    import re
    d, moi = ma_hoan(), 0
    for k, v in cap.items():
        k, v = chuan_ma(k), str(v or "").strip()
        if k and re.fullmatch(r"[0-9A-Z]{10,20}", v) and (d.get(k) or {}).get("ma_san") != v:
            d[k] = {"ma_san": v, "kenh": kenh, "luc": datetime.now().strftime("%Y-%m-%d %H:%M")}
            moi += 1
    tmp = MA_HOAN_F + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, MA_HOAN_F)
    return moi


def nhap_tra():
    """{ID đơn Nhanh: phiếu nhập trả} — đơn đã được kho nhập trả trên Nhanh (gồm đơn trả '<mã sàn>R')."""
    return _doc("nhap_tra.json") or {}


def don_tra(ngay=14):
    """Khách TRẢ HÀNG đã nhập trả trên Nhanh: Nhanh tạo đơn trả '<mã đơn sàn>R' (không MVĐ) kèm phiếu nhập trả."""
    return [o for o in orders().values() if o["ma_san"].endswith("R") and o["st"] in HOAN_ST
            and (_ngay(o["tao"]) or datetime.now().date()) >= datetime.now().date() - timedelta(days=ngay)]


def ton_sku(sku):
    return products().get(str(sku).upper()) or products().get(str(sku))


def bung_combo(ma, sl=1):
    """SKU combo CB-… → [(SKU con, SL)] (theo thành phần combo trên Nhanh); SKU thường → [(ma, sl)]."""
    p = products().get(str(ma)) or {}
    if p.get("combo"):
        return [(c["ma"], (c.get("sl") or 1) * sl) for c in p["combo"]]
    return [(str(ma), sl)]


def ton_combo(ma):
    """Số combo bán được = min(có thể bán SP con // SL trong combo). None nếu không phải combo / thiếu dữ liệu."""
    p = products().get(str(ma)) or {}
    if not p.get("combo"):
        return None
    xs = []
    for c in p["combo"]:
        con = products().get(c["ma"]) or {}
        if con.get("co_the_ban") is None:
            return None
        xs.append(max(0, int(con["co_the_ban"])) // max(1, int(c.get("sl") or 1)))
    return min(xs) if xs else None


def link_sp(sku):
    import urllib.parse
    return f"https://nhanh.vn/product/item/index?name={urllib.parse.quote(sku)}&businessId={BIZ}"


def _ngay(s):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def chot_ca():
    """Số đơn từng kênh: chưa gửi (theo trạng thái), đã giao ĐVVC hôm nay."""
    hn = datetime.now().date()
    out = {}
    for o in orders().values():
        k = out.setdefault(o["kenh"], {"chua_gui": [], "gui_hom_nay": 0})
        if o["st"] in CHUA_GUI_ST:
            k["chua_gui"].append(o)
        # đơn sàn không có ngày gửi ĐVVC → coi "chuyển sang Đang chuyển (59) hôm nay" là đã bàn giao hôm nay
        if _ngay(o["gui_dvvc"]) == hn or (o["st"] == 59 and _ngay(o["cap_nhat"]) == hn):
            k["gui_hom_nay"] += 1
    return out


def hang_hoan(ngay=14):
    """Đơn đang/đã hoàn trên Nhanh (từ lúc bot bắt đầu theo dõi, tối đa `ngay` ngày)."""
    m = meta()
    moc = max(datetime.now().date() - timedelta(days=ngay), _ngay(m.get("bat_dau", "")) or datetime.now().date())
    return [o for o in orders().values() if o["st"] in HOAN_ST and o["mvd"] and (_ngay(o["cap_nhat"]) or moc) >= moc]


# ======================= chạy =======================

def bao_loi(msg):
    """Hết phiên / lỗi: nhắn chủ shop tối đa 1 lần / 6 giờ."""
    m = meta()
    try:
        last = datetime.strptime(m.get("bao_loi_luc", "2000-01-01 00:00"), "%Y-%m-%d %H:%M")
    except ValueError:
        last = datetime(2000, 1, 1)
    m["loi"] = msg
    if (datetime.now() - last).total_seconds() > 6 * 3600:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import lark as Lk, ticket as TK
            TK.init(Lk.load_env(), start_worker=False)
            for u in TK.duyet_ids():
                goi_y = ("Bot đọc Nhanh qua API: báo Claude kiểm tra; nếu mã hết hạn/bị thu hồi thì gõ <b>/ketnoinhanh</b> để nối lại."
                         if "API" in msg else "Nhắn <b>/dangnhapnhanh</b> cho bot kho khi đang ngồi máy Mac — bot mở cửa sổ "
                         "để anh/chị đăng nhập lại.")
                TK.tsend(u, f"⚠️ Bot kho không đọc được Nhanh.vn: {TK.esc(msg)}\n{goi_y}")
            m["bao_loi_luc"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        except BaseException as e:
            print("không nhắn được:", e)
    _ghi("meta.json", m)


def gmv_nv(tu, den):
    """GMV bán lẻ theo người bán từ hoá đơn Nhanh (/pos/bill/index): NV bán hàng nếu có gắn, không thì người tạo
    hoá đơn (NVBH đứng quầy). Hoá đơn trả trừ ra. -> {tên đầy đủ: {"gmv", "hd"}}; ghi thêm logs/nhanh/gmv_nv.json."""
    out = {}
    with Phien() as ph:
        for b in ph.pages("/pos/bill/index", max_pages=60, fromDate=tu, toDate=den):
            i = b.get("info") or {}
            ai = (i.get("saleName") or i.get("createdByName") or "").strip()
            if not ai:
                continue
            tien = float((b.get("payment") or {}).get("totalAmount") or 0)
            dau = -1 if "trả" in str(i.get("typeName", "")).lower() else 1
            x = out.setdefault(ai, {"gmv": 0.0, "hd": 0})
            x["gmv"] += dau * tien; x["hd"] += 1
    _ghi("gmv_nv.json", {"tu": tu, "den": den, "luc": datetime.now().strftime("%Y-%m-%d %H:%M"), "nv": out})
    return out


def sau_sync():
    """Đồng bộ xong: báo nhóm Kho đơn vừa huỷ sau khi in (rút kiện trước khi shipper tới)."""
    import subprocess
    try:
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "xuat_kho.py"),
                        "canhhuy", "--send"], timeout=120)
    except Exception as e:
        print("canh huy loi:", e)
    try:   # hàng về đã nhập Nhanh chưa / nhập đúng số chưa (đối chiếu phiếu nhập)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "kho_flow.py"),
                        "nhapnhanh", "--send"], timeout=180)
    except Exception as e:
        print("doi chieu nhap loi:", e)
    try:   # hàng hoàn xấu Nhanh đã nhập trả → trừ lại tồn (chủ shop 21/11; chỉ ghi khi có logs/tru_ton_bat)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tru_ton.py"),
                        "chay", "--send"], timeout=300)
    except Exception as e:
        print("tru ton loi:", e)
    try:   # Nhanh đã nhập hoàn / nhập trả → tick bảng 09 + đóng ticket QLBH + kiểm SKU đơn đi đổi (nhap_hoan.py)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "nhap_hoan.py"),
                        "dongbo", "--send"], timeout=180)
    except Exception as e:
        print("nhap hoan loi:", e)
    try:   # báo in đơn tự động theo giờ (xuat_kho.py bao_in; máy chỉ có lượt 30 phút vẫn báo được)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "xuat_kho.py"),
                        "baoin", "--send"], timeout=120)
    except Exception as e:
        print("bao in loi:", e)
    try:   # hoả tốc đổi size chưa đổi quá 30 phút → nhắc nhóm Kho (cua_hang.py nhac_hoatoc)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "cua_hang.py"),
                        "hoatoc", "--send"], timeout=120)
    except Exception as e:
        print("nhac hoa toc loi:", e)
    try:   # vật tư đóng gói: trừ theo đơn đã gửi, gần hết thì nhắn Zalo đặt hàng (chủ shop 03/12, bao_bi.py)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "bao_bi.py"),
                        "chay", "--send"], timeout=300)
    except Exception as e:
        print("bao bi loi:", e)
    try:   # sổ huỷ sau in / yêu cầu hoàn lên Sheet (chủ shop 14/11)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "so_sheet.py"),
                        "dongbo"], timeout=300)
    except Exception as e:
        print("so_sheet loi:", e)


if __name__ == "__main__":
    a = sys.argv[1:] or ["help"]
    if a[0] == "gmv":   # nhanh.py gmv YYYY-MM-DD YYYY-MM-DD -> JSON (bot HCNS xếp rank NVBH)
        import nhanh_api as NA
        if NA.co_api():
            print(json.dumps(NA.gmv_nv(a[1], a[2]), ensure_ascii=False)); sys.exit(0)
        try:
            print(json.dumps(gmv_nv(a[1], a[2]), ensure_ascii=False))
        except CanDangNhap as e:
            print(json.dumps({"_loi": "chua_dang_nhap"})); sys.exit(2)
        sys.exit(0)
    if a[0] == "login":
        sys.exit(0 if login() else 1)
    elif a[0] == "sync":
        import nhanh_api as NA
        if NA.co_api() and "--nhanh" in a:   # 3 phút/lần (7h–23h): tồn + đơn vừa đổi, rồi báo đơn huỷ sau in
            if not (7 <= datetime.now().hour < 23):
                sys.exit(0)
            try:
                print(NA.sync_nhanh())
            except Exception as e:
                print("đọc nhanh lỗi:", e); sys.exit(1)   # lượt 30 phút sẽ báo lỗi nếu Nhanh hỏng thật
            try:
                import subprocess
                subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "xuat_kho.py"),
                                "canhhuy", "--send"], timeout=120)
            except Exception as e:
                print("canh huy loi:", e)
            for f_, lenh_ in (("xuat_kho.py", "baoin"), ("cua_hang.py", "hoatoc")):   # báo in đơn theo giờ + hoả tốc chưa đổi size
                try:
                    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), f_),
                                    lenh_, "--send"], timeout=120)
                except Exception as e:
                    print(lenh_, "loi:", e)
            try:   # phiếu chuyển kho Q2→PN: thẻ nhận hàng + đối chiếu Nhanh đã nhận
                subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "chuyen_kho.py"),
                                "quet", "--send"], timeout=120)
            except Exception as e:
                print("chuyen kho loi:", e)
            sys.exit(0)
        if NA.co_api():   # có Open API: đọc thẳng máy chủ Nhanh, 24/24, không cần Chrome
            try:
                print(NA.sync())
            except Exception as e:
                bao_loi(f"lỗi API Nhanh: {e}"[:300]); raise
            sau_sync()
            sys.exit(0)
        if "--gio" in a and not (7 <= datetime.now().hour < 23):
            sys.exit(0)
        try:
            print(sync())
        except CanDangNhap as e:
            bao_loi(str(e)); sys.exit(2)
        except Exception as e:
            bao_loi(f"lỗi đồng bộ: {e}"[:300]); raise
        sau_sync()
    elif a[0] == "nhap":
        print(nhap() or "không có file orbit-nhanh-sync-*.json trong Downloads")
    elif a[0] == "xem":
        m = meta(); print(m)
        cc = chot_ca()
        for k, v in cc.items():
            print(TEN_KENH.get(k, k), "chưa gửi", len(v["chua_gui"]), "gửi hôm nay", v["gui_hom_nay"])
        print("hàng hoàn theo dõi:", len(hang_hoan()))
    else:
        print(__doc__)
