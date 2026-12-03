#!/usr/bin/env python3
"""Đọc Nhanh.vn qua Open API v3 (không cần Chrome, không bị Cloudflare). Ghi cùng định dạng cache với nhanh.py sync
(logs/nhanh/products.json, orders.json, meta.json) nên mọi chỗ khác của bot dùng y nguyên.

Mã lấy bằng tools/ket-noi-nhanh-api.sh (chủ shop chạy) → ~/.config/orbit-kho/nhanh_api.env
(NHANH_APP_ID, NHANH_SECRET, NHANH_ACCESS_TOKEN, NHANH_BUSINESS_ID, NHANH_HET_HAN). Token sống 1 năm, không refresh.
Tài liệu: https://developers.nhanh.group/pos/  ·  giới hạn 150 lần gọi / 30 giây / URL.
"""
import json, os, time, urllib.request, urllib.error
from datetime import datetime, timedelta

ENV = os.path.expanduser("~/.config/orbit-kho/nhanh_api.env")
BASE = "https://pos.open.nhanh.vn/v3.0"
KENH_ID = {48: "tiktok", 42: "shopee"}   # còn lại (Admin/Website/Facebook/Zalo…) = "ngoai"
TEN_ST = {40: "Đã đóng gói", 42: "Đang đóng gói", 43: "Chờ thu gom", 54: "Đơn mới", 55: "Đang xác nhận", 56: "Đã xác nhận",
          57: "Chờ khách xác nhận", 58: "Hãng vận chuyển hủy đơn", 59: "Đang chuyển", 60: "Thành công", 61: "Thất bại",
          63: "Khách hủy", 64: "Hệ thống hủy", 68: "Hết hàng", 71: "Đang chuyển hoàn", 72: "Đã chuyển hoàn",
          73: "Đổi kho xuất hàng", 74: "Xác nhận hoàn"}


def env():
    d = {}
    if os.path.exists(ENV):
        for line in open(ENV):
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1)
                d[k] = v
    return d


def co_api():
    e = env()
    return bool(e.get("NHANH_APP_ID") and e.get("NHANH_ACCESS_TOKEN") and e.get("NHANH_BUSINESS_ID"))


class LoiApi(Exception):
    pass


def goi(path, body):
    e = env()
    url = f"{BASE}/{path}?appId={e['NHANH_APP_ID']}&businessId={e['NHANH_BUSINESS_ID']}"
    for lan in range(4):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": e["NHANH_ACCESS_TOKEN"], "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.load(r)
        except urllib.error.HTTPError as x:
            try:
                j = json.loads(x.read().decode() or "{}")
            except Exception:
                j = {"code": 0, "messages": f"HTTP {x.code}"}
        except Exception as x:
            j = {"code": 0, "messages": repr(x)[:200]}
        if j.get("code") == 1:
            return j
        if j.get("errorCode") == "ERR_429":   # bị khoá tạm: chờ tới unlockedAt
            cho = max(5, int((j.get("data") or {}).get("unlockedAt", time.time() + 30) - time.time()) + 2)
            time.sleep(min(cho, 120)); continue
        msg = str(j.get("messages", ""))
        if lan < 3 and ("HTTP 5" in msg or msg.startswith(("URLError", "TimeoutError", "timeout"))):
            time.sleep(3); continue
        raise LoiApi(f"{path}: {j.get('errorCode') or ''} {j.get('messages')}"[:300])
    raise LoiApi(f"{path}: thử 4 lần không được")


def tat_ca(path, filters, size=100, toi_da=200, extra=None, sort=True):
    out, nxt, n = [], None, 0
    while n < toi_da:
        body = {"filters": filters, "paginator": {"size": size}}
        if sort:   # order/list không cho sort (mặc định id giảm dần)
            body["paginator"]["sort"] = {"id": "desc"}
        if nxt:
            body["paginator"]["next"] = nxt
        if extra:
            body.update(extra)
        j = goi(path, body)
        out += j.get("data") or []
        nxt = (j.get("paginator") or {}).get("next")
        n += 1
        if not nxt:
            break
        time.sleep(0.25)
    return out


def _gio(ts):
    try:
        return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M:%S") if ts else ""
    except (TypeError, ValueError):
        return str(ts or "")


def _so(x):
    try:
        f = float(x)
        return int(f) if f == int(f) else f
    except (TypeError, ValueError):
        return None


KHO_Q2 = "205577"   # KHO TỔNG - CN QUẬN 2 (206425 = KHO CỬA HÀNG - CN PHÚ NHUẬN)
KHO_PN = "206425"


def products():
    prods = {}
    for x in tat_ca("product/list", {"gpid": 3}):   # sản phẩm con + sản phẩm đơn (bỏ sản phẩm cha)
        if not x.get("code"):
            continue
        tong = x.get("inventory") or {}
        # Chủ shop 15/11/2026: tồn = KHO TỔNG - CN QUẬN 2 (205577), không cộng kho cửa hàng Phú Nhuận.
        inv = next((d for d in tong.get("depots") or [] if str(d.get("id")) == KHO_Q2), None)
        if inv is None:
            inv = {} if tong.get("depots") else tong      # SP không có dòng kho Q2 = Q2 không có hàng
        ton, giao = _so(inv.get("remain")), _so(inv.get("shipping")) or 0
        # "remain" của API = tồn gồm cả hàng đang giao; hàng THỰC Ở KHO (để kiểm kho) = remain - shipping
        # (khớp cột remainInDepot trên web Nhanh, đã đối chiếu 12 SKU ngày 12/11/2026)
        prods[x["code"]] = {"ten": x.get("name"), "ton": ton, "trong_kho": None if ton is None else ton - giao,
                            "co_the_ban": _so(inv.get("available")), "dang_giao": _so(inv.get("shipping")),
                            "giu": _so(inv.get("holding")), "loi": _so(inv.get("damaged")),
                            "ton_tat_ca": _so(tong.get("remain")), "co_the_ban_tat_ca": _so(tong.get("available"))}
        # SỐ ĐẾM TRÊN KỆ (kho chốt 03/12/2026: hàng đã đóng gói chờ shipper để KHU RIÊNG, không đếm) = remain − đang giao − đang giữ
        # = "Có thể bán" của web Nhanh. Kiểm kho so số đếm với số này.
        prods[x["code"]]["dem_duoc"] = (_so(inv.get("available")) if inv.get("available") is not None
                                        else (None if ton is None else ton - giao - (_so(inv.get("holding")) or 0)))
        pn = next((d for d in tong.get("depots") or [] if str(d.get("id")) == KHO_PN), {})   # kho cửa hàng PN (NVBH kiểm)
        r_pn = _so(pn.get("remain"))
        prods[x["code"]]["trong_kho_pn"] = 0 if r_pn is None else r_pn - (_so(pn.get("shipping")) or 0)
        prods[x["code"]]["dem_duoc_pn"] = (_so(pn.get("available")) if pn.get("available") is not None
                                           else (0 if r_pn is None else r_pn - (_so(pn.get("shipping")) or 0) - (_so(pn.get("holding")) or 0)))
        if x.get("combos"):   # combo CB-…: tồn tính theo SP con, bán combo = bán SP con
            prods[x["code"]]["combo"] = [{"ma": c.get("code"), "sl": _so(c.get("quantity")) or 1} for c in x["combos"] if c.get("code")]
    return prods


def xuat_hom_nay(depot, ngay=None):
    """Hàng ĐI khỏi 1 kho trong ngày (mọi phiếu XUẤT: bán lẻ, đơn online, xuất khác…) → {SKU: SL}. Chỉ đọc."""
    ngay = ngay or datetime.now().strftime("%Y-%m-%d")
    out = {}
    for b in tat_ca("bill/list", {"fromDate": ngay, "toDate": ngay, "type": 2, "depotIds": [int(depot)]}, toi_da=30, sort=False):
        if str(b.get("depotId") or depot) != str(depot):
            continue
        for p in b.get("products") or []:
            if p.get("code"):
                out[p["code"]] = out.get(p["code"], 0) + (_so(p.get("quantity")) or 0)
    return out


def phieu_nhap(tu, den=None):
    """Phiếu NHẬP kho (type 1: mode 5 nhập NCC, 10 nhập khác) từ ngày tu → [{id, ngay, kho, mo_ta, sp: {SKU: SL}}]. Chỉ đọc."""
    den = den or datetime.now().strftime("%Y-%m-%d")
    out = []
    for b in tat_ca("bill/list", {"fromDate": tu, "toDate": den, "type": 1, "modes": [5, 10]}, toi_da=20, sort=False):
        sp = {}
        for p in b.get("products") or []:
            if p.get("code"):
                sp[p["code"]] = sp.get(p["code"], 0) + (_so(p.get("quantity")) or 0)
        out.append({"id": str(b.get("id")), "ngay": str(b.get("date") or ""), "kho": str(b.get("depotId") or ""),
                    "mo_ta": str(b.get("description") or "")[:80], "sp": sp})
    return out


def orders(ngay=14):
    tu = int((datetime.now() - timedelta(days=ngay)).timestamp())
    dons = {}
    for o in tat_ca("order/list", {"createdAtFrom": tu, "createdAtTo": int(time.time())}, toi_da=400, sort=False):
        d = _don(o)
        dons[d["id"]] = d
    return dons


def _don(o):
    i, c, ch = o.get("info") or {}, o.get("carrier") or {}, o.get("channel") or {}
    try:
        import nhanh as _NH
        dh = _NH.doi_hang(o)
    except Exception:
        dh = {}
    return {**dh,
            "id": str(i.get("id")), "kenh": KENH_ID.get(_so(ch.get("saleChannel")), "ngoai"),
            "ma_san": str(ch.get("appOrderId") or ""), "mvd": str(c.get("carrierCode") or ""), "dvvc": c.get("name") or "",
            "st": _so(i.get("status")), "st_ten": i.get("statusName") or TEN_ST.get(_so(i.get("status")), ""), "tao": _gio(i.get("createdAt")),
            "cap_nhat": _gio(i.get("updatedAt")), "gui_dvvc": _gio(c.get("sendCarrierAt")), "kho": str(i.get("depotId") or ""),
            "sp": [{"ma": p.get("code"), "sl": _so(p.get("quantity"))} for p in (o.get("products") or [])]}


def nhap_tra(ngay=14):
    """Phiếu NHẬP TRẢ hàng (type 1 mode 1) → {ID đơn Nhanh gốc: {bill, luc, nguoi}}. Đơn sàn trả: Nhanh tạo đơn '<mã sàn>R'
    (orderId của phiếu); đơn web trả: phiếu ghi 'Trả từ đơn: <ID gốc>'. Chỉ lưu ID, không lưu ghi chú/khách."""
    import re
    tu = (datetime.now() - timedelta(days=ngay)).strftime("%Y-%m-%d")
    out = {}
    for b in tat_ca("bill/list", {"fromDate": tu, "toDate": datetime.now().strftime("%Y-%m-%d"), "type": 1, "modes": [1]},
                    toi_da=60, sort=False):
        cr = b.get("created") or {}
        v = {"bill": str(b.get("id")), "luc": _gio(cr.get("createdAt")), "nguoi": str(cr.get("name") or ""),
             "kho": str(b.get("depotId") or ""),   # trừ tồn hàng hoàn lỗi (tru_ton.py) cần kho + SP Nhanh đã cộng lại
             "sp": [[p.get("code"), _so(p.get("quantity")) or 0, p.get("id")] for p in b.get("products") or [] if p.get("code")]}
        g = re.search(r"Trả từ đơn:\s*(\d+)", str(b.get("description") or ""))
        for k in ([g.group(1)] if g else []) + ([str(b.get("orderId"))] if b.get("orderId") else []):
            out[k] = v
    return out


class Khoa:
    """Khoá file: đọc đủ (30 phút) và đọc nhanh (3 phút) không ghi đè cache của nhau."""
    def __init__(self, cho=True):
        self.cho = cho

    def __enter__(self):
        import fcntl
        import nhanh as NH
        os.makedirs(NH.CACHE, exist_ok=True)
        self.f = open(os.path.join(NH.CACHE, ".khoa"), "w")
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | (0 if self.cho else fcntl.LOCK_NB))
            return True
        except BlockingIOError:
            return False

    def __exit__(self, *a):
        self.f.close()


def sync_nhanh(phut=8):
    """Đọc NHANH 3 phút/lần: tồn mọi SKU (2 kho) + đơn vừa tạo/đổi trạng thái trong `phut` phút → gộp vào cache.
    Phần nặng (đơn 14 ngày, nhập trả, ghi Sheet, đối chiếu) vẫn ở sync() 30 phút/lần. Đang có lượt khác chạy → bỏ qua."""
    import nhanh as NH
    with Khoa(cho=False) as ok:
        if not ok:
            return "đang có lượt đọc khác — bỏ qua"
        prods = products()
        now_ = int(time.time())
        moi = [_don(o) for o in tat_ca("order/list", {"updatedAtFrom": now_ - phut * 60, "updatedAtTo": now_}, toi_da=40, sort=False)]
        dons = NH.orders() or {}
        for d in moi:
            dons[d["id"]] = d
        m = NH.meta() or {}
        m.update(dong_bo=datetime.now().strftime("%Y-%m-%d %H:%M"), so_sp=len(prods), so_don=len(dons), loi="", nguon="api")
        NH._ghi("products.json", prods); NH._ghi("orders.json", dons); NH._ghi("meta.json", m)
        return f"{m['dong_bo']} · {len(prods)} SKU · {len(moi)} đơn mới/đổi"


def sync(ngay=14):
    with Khoa():
        return _sync(ngay)


def _sync(ngay=14):
    import nhanh as NH
    prods, dons = products(), orders(ngay)
    try:
        NH._ghi("nhap_tra.json", nhap_tra(ngay))
    except Exception as e:  # noqa: BLE001 — thiếu phiếu nhập trả không được làm hỏng đồng bộ đơn/tồn
        print("nhanh_api: đọc phiếu nhập trả lỗi", e)
    m = NH.meta() or {}
    m.setdefault("bat_dau", datetime.now().strftime("%Y-%m-%d %H:%M"))
    m.update(dong_bo=datetime.now().strftime("%Y-%m-%d %H:%M"), so_sp=len(prods), so_don=len(dons), loi="", nguon="api")
    NH._ghi("products.json", prods); NH._ghi("orders.json", dons); NH._ghi("meta.json", m)
    return m


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if not co_api():
        print("Chưa có mã API Nhanh → chủ shop chạy: bash ~/kho-agent/tools/ket-noi-nhanh-api.sh"); sys.exit(2)
    print(sync())


def gmv_nv(tu, den):
    """GMV bán lẻ theo người bán (hoá đơn bán lẻ mode 2): NV bán hàng nếu có gắn, không thì người tạo hoá đơn.
    Hoá đơn xuất (type 2) cộng, hoá đơn nhập trả lại (type 1) trừ. tu/den: YYYY-MM-DD (tối đa 31 ngày)."""
    import nhanh as NH
    out = {}
    for b in tat_ca("bill/list", {"modes": [2], "fromDate": tu, "toDate": den}, toi_da=300, sort=False):
        ai = ((b.get("sale") or {}).get("name") or (b.get("created") or {}).get("name") or "").strip()
        if not ai:
            continue
        tien = float((b.get("payment") or {}).get("amount") or 0)
        dau = -1 if _so(b.get("type")) == 1 else 1
        x = out.setdefault(ai, {"gmv": 0.0, "hd": 0})
        x["gmv"] += dau * tien
        x["hd"] += 1 if dau > 0 else 0
    NH._ghi("gmv_nv.json", {"tu": tu, "den": den, "luc": datetime.now().strftime("%Y-%m-%d %H:%M"), "nv": out, "nguon": "api"})
    return out


SAN_ECOM = {"shopee": 8195, "tiktok": 8855}   # appId sàn trong API ecom (khác saleChannel)
TEN_TRA = {1: "hoàn tiền ngay", 2: "trả hàng hoàn tiền", 3: "đổi mới"}


def don_theo_id(oid):
    """Đơn Nhanh theo ID (ưu tiên cache, không có thì gọi order/list ids)."""
    import nhanh as NH
    o = NH.orders().get(str(oid))
    if o:
        return o
    try:
        d = goi("order/list", {"filters": {"ids": [int(oid)]}, "paginator": {"size": 5}}).get("data") or []
    except Exception:
        return None
    for x in d:
        i, c, ch = x.get("info") or {}, x.get("carrier") or {}, x.get("channel") or {}
        return {"id": str(i.get("id")), "kenh": KENH_ID.get(_so(ch.get("saleChannel")), "ngoai"),
                "ma_san": str(ch.get("appOrderId") or ""), "mvd": str(c.get("carrierCode") or ""),
                "st": _so(i.get("status")), "st_ten": TEN_ST.get(_so(i.get("status")), ""),
                "sp": [{"ma": p.get("code"), "sl": _so(p.get("quantity"))} for p in (x.get("products") or [])]}
    return None


def tra_hoan(mvd):
    """MVĐ hoàn SAU GIAO (khách trả hàng trên Shopee/TikTok, mã vận đơn khác đơn đi) → yêu cầu trả hàng + đơn gốc.
    Trả dict {kenh, ma_san, nhanh_id, return_id, loai, ly_do, tt_san, sp:[{ma, sl}], sp_san:[tên sàn]} hoặc None."""
    if not co_api() or not mvd:
        return None
    # tra đúng sàn trước (bài dạy D001): mã SPX → Shopee, còn lại (TikTok/J&T/VTP…) → TikTok; không thấy thì tra sàn kia
    thu_tu = ["shopee", "tiktok"] if str(mvd).upper().startswith("SPX") else ["tiktok", "shopee"]
    for kenh in thu_tu:
        app = SAN_ECOM[kenh]
        try:
            d = goi("ecom/return", {"filters": {"appId": app, "returnIdOrReturnTrackingNumber": str(mvd)},
                                    "paginator": {"icpp": 5}}).get("data") or []
        except Exception:
            continue
        if not d:
            continue
        x = d[0]
        ps = x.get("productsInfor") or []
        r = {"kenh": kenh, "ma_san": str(x.get("originalEcomOrderId") or ""), "nhanh_id": str(x.get("nhanhOrderId") or ""),
             "return_id": str(x.get("returnId") or ""), "loai": TEN_TRA.get(_so(x.get("returnType")), ""),
             "ly_do": (x.get("reasonInfor") or {}).get("reasonName") or (x.get("reasonInfor") or {}).get("reasonDescription") or "",
             "tt_san": (x.get("ecomStatus") or {}).get("name") or "",
             "sp_san": [f"{p.get('name', '')[:60]} {('· ' + p['sku']) if p.get('sku') else ''} x{p.get('quantity')}".strip() for p in ps],
             "sp": []}
        # Bài dạy D002: chỉ lấy ĐÚNG món + số lượng khách yêu cầu trả (khách mua nhiều có thể trả 1 phần).
        # Shopee ghi mã SKU; TikTok chỉ ghi phân loại ("Xanh Jean, M") → ghép với từng dòng của đơn gốc trên Nhanh.
        o = don_theo_id(r["nhanh_id"]) if r["nhanh_id"] else None
        r["don_goc"] = (o or {}).get("sp", [])
        r["sp"], r["chua_ghep"] = ghep_tra(ps, r["don_goc"])
        return r
    return None


SIZE = {"XS", "S", "M", "L", "XL", "XXL", "2XL", "3XL", "FREESIZE", "FREE"}


def _bo_dau(t):
    import unicodedata
    t = unicodedata.normalize("NFD", str(t or "").lower().replace("đ", "d"))
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _tu(t):
    import re
    return {w for w in re.findall(r"[a-z0-9]+", _bo_dau(t)) if len(w) >= 3}


# màu tương đương giữa tên phân loại sàn và mã/tên Nhanh (đã gặp: TikTok "Be" = Nhanh "TRANG")
MAU_DONG = {"be": "trang", "kem": "trang", "white": "trang", "trang": "trang", "black": "den", "den": "den",
            "xanh": "xanh", "blue": "xanh", "jean": "xanh", "navy": "xanh", "xam": "xam", "grey": "xam", "gray": "xam",
            "do": "do", "red": "do", "nau": "nau", "brown": "nau"}
MAU_ALL = set(MAU_DONG.values())


def _mau(t):
    import re
    return {MAU_DONG[w] for w in re.findall(r"[a-z]+", _bo_dau(t)) if w in MAU_DONG}


def ghep_tra(ps, don_goc):
    """Món khách trả (phiếu sàn) → [{ma, sl}] SKU Nhanh + [tên món chưa ghép được].
    Ưu tiên: SKU sàn có trên Nhanh → khớp dòng đơn gốc theo size + màu + tên mẫu → đơn còn đúng 1 dòng."""
    import nhanh as NH
    prods = NH.products()
    con = [{"ma": str(x["ma"]), "sl": x.get("sl") or 1} for x in don_goc]
    out, chua = [], []
    for p in ps:
        sl = _so(p.get("quantity")) or 1
        sku = str(p.get("sku") or "").strip().upper()
        if sku in prods:
            out.append({"ma": sku, "sl": sl})
            for c in con:
                if c["ma"].upper() == sku:
                    c["sl"] -= sl
            continue
        bien = [x.strip() for x in str(p.get("sku") or "").split(",") if x.strip()]
        size = next((x.upper() for x in reversed(bien) if x.upper() in SIZE), "")
        mau = _mau(" ".join(x for x in bien if x.upper() not in SIZE))
        ten = _tu(p.get("name"))
        best, diem = None, 0
        for c in con:
            if c["sl"] <= 0:
                continue
            ma, tn = c["ma"].upper(), (prods.get(c["ma"]) or prods.get(c["ma"].upper()) or {}).get("ten", "")
            d = 0
            if size and (ma.endswith("-" + size) or _bo_dau(tn).rstrip().endswith(" " + size.lower())):
                d += 3
            mc = _mau(ma.replace("-", " ") + " " + tn)
            d += 2 * len(mau & mc)
            if mau and (mc & MAU_ALL) and not (mau & mc):   # sàn ghi màu khác hẳn màu của dòng này
                d -= 2
            d += 0.5 * len(ten & (_tu(tn) | _tu(ma.replace("-", " "))))
            if d > diem:
                best, diem = c, d
        if not best:
            left = [c for c in con if c["sl"] > 0]
            best = left[0] if len(left) == 1 else None
        if best:
            out.append({"ma": best["ma"], "sl": sl}); best["sl"] -= sl
        else:
            chua.append(f"{str(p.get('name', ''))[:50]} · {p.get('sku') or ''} x{sl}")
    return out, chua
