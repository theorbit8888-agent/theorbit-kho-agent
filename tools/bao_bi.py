#!/usr/bin/env python3
"""BAO BÌ ĐÓNG GÓI (chủ shop 03/12/2026): túi, tag mác, thẻ cào, dây, mẫu nước hoa… — trừ tồn TƯƠNG ĐỐI theo đơn đã gửi,
gần hết thì nhắn Zalo đặt hàng (xưng em, gọi anh).

• Bảng Sheet "11 · BAO BÌ ĐÓNG GÓI": mỗi vật tư 1 dòng — kho/chủ shop tự điền + sửa:
    Tính theo   "đơn" (1 đơn dùng N cái, VD túi) | "sản phẩm" (mỗi món dùng N cái, VD tag)
    Định mức    N
    Áp dụng     "tất cả" | "online" (đơn sàn/web + đơn đổi đi) | "cửa hàng" (hoá đơn bán lẻ)
    Tồn         số đếm thực tế; bot tự trừ dần. Kho đếm lại → sửa thẳng ô này hoặc /baobi kiem
    Mức báo     còn ≤ số này thì đặt hàng; để trống = tự tính đủ dùng 7 ngày
    Số đặt mỗi lần
• SĐT Zalo người nhận đặt hàng KHÔNG để trong Sheet / code (chủ shop 03/12): nằm trong file cài đặt máy chủ cạnh token bot
  ~/.config/orbit-kho/zalo.env (quyền 600) — chủ shop NHẮN RIÊNG bot: /baobi zalo so 09xxxxxxxx (bot tự ghi file).
  Không có file thì đọc ZALO_DAT_HANG trong lark.env. Mọi vật tư đặt chung 1 số.
  Dòng chưa có Tồn hoặc Định mức → bot bỏ qua (không đoán).
• Đơn tính (chủ shop chốt): đơn online đã giao ĐVVC (TikTok/Shopee/Web, gồm đơn đi đổi), hoá đơn bán lẻ cửa hàng
  (cần Nhanh Open API). Mỗi đơn / hoá đơn chỉ trừ 1 lần (sổ logs/bao_bi.json). Lần chạy đầu: chỉ ghi mốc, không trừ
  đơn cũ (Tồn kho đếm đã gồm). Đơn trả / đơn về không tính.
• Chạy: sau mỗi lần đồng bộ Nhanh (nhanh.sau_sync → `bao_bi.py chay --send`).
• Gần hết → gom theo SĐT Zalo, 1 tin đặt hàng. GỬI ZALO TỰ ĐỘNG: máy chủ gõ phím trên Zalo desktop (đang đăng nhập Zalo
  của shop): tìm SĐT → mở chat → dán tin → Enter. BẬT SẴN (chủ shop 03/12: máy chủ lên bản là chạy, không thao tác thêm);
  chủ shop tắt bằng /baobi zalo tat (file logs/bao_bi_zalo_tat). Lần ĐẦU gửi được → bot nhắn riêng chủ shop kiểm đúng người
  chưa. Gửi lỗi (chưa có số / chưa cấp quyền Trợ năng / chưa cài Zalo) → tin soạn sẵn vào nhóm Kho cho người trực gửi tay +
  nhắn riêng chủ shop thiếu gì (mỗi lỗi tối đa 1 lần/ngày). Đã đặt → không nhắc lại 3 ngày; /baobi nhap … (hàng về) xoá mốc.
Lệnh (nhóm Kho): /baobi · /baobi nhap túi 500 · /baobi kiem tag 320 · /baobi dadat túi|het
Chủ shop (nhắn riêng bot): /baobi zalo so SĐT · /baobi zalo thu SĐT · /baobi zalo tat | bat
"""
import json, os, re, subprocess, sys, time, unicodedata
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ticket as TK
import orbit_tg as TG
import nhanh as NH

esc, tsend = TK.esc, TK.tsend
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BANG = "11 · BAO BÌ ĐÓNG GÓI"
COLS = ["Vật tư", "Đơn vị", "Tính theo", "Định mức", "Áp dụng", "Tồn", "Mức báo", "Số đặt mỗi lần",
        "Dùng TB/ngày", "Còn đủ (ngày)", "Đã đặt lúc", "Cập nhật", "Ghi chú"]
MAU = [   # dòng mẫu lần đầu — kho sửa lại cho đúng (định mức, áp dụng), điền Tồn
    {"Vật tư": "Túi đóng gói", "Đơn vị": "cái", "Tính theo": "đơn", "Định mức": 1, "Áp dụng": "tất cả"},
    {"Vật tư": "Tag mác", "Đơn vị": "cái", "Tính theo": "sản phẩm", "Định mức": 1, "Áp dụng": "tất cả"},
    {"Vật tư": "Thẻ cào", "Đơn vị": "cái", "Tính theo": "đơn", "Định mức": 1, "Áp dụng": "tất cả"},
    {"Vật tư": "Dây", "Đơn vị": "cái", "Tính theo": "đơn", "Định mức": 1, "Áp dụng": "tất cả"},
    {"Vật tư": "Mẫu nước hoa (bump)", "Đơn vị": "chai", "Tính theo": "đơn", "Định mức": 1, "Áp dụng": "tất cả"},
]
DA_GUI_ST = {59, 60} | NH.HOAN_ST   # đã rời kho (đang chuyển / thành công / hoàn) → đã đóng gói
SO = os.path.join(ROOT, "logs", "bao_bi.json")
CONG_TAC = os.path.join(ROOT, "logs", "bao_bi_zalo_tat")   # có file = chủ shop đã TẮT gửi Zalo
ENV_F = os.path.expanduser("~/.config/orbit-kho/zalo.env")   # SĐT Zalo đặt hàng (ngoài repo, quyền 600)
NGAY_TB, NGAY_DU, NGAY_NHAC_LAI = 7, 7, 3


def now():
    return datetime.now()


def _bo_dau(t):
    t = unicodedata.normalize("NFD", str(t or "").replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def _so(x):
    try:
        return float(str(x).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _n(x):
    return int(x) if float(x).is_integer() else round(x, 1)


def _doc():
    try:
        return json.load(open(SO, encoding="utf-8"))
    except Exception:
        return {}


def _ghi(st):
    os.makedirs(os.path.dirname(SO), exist_ok=True)
    tmp = SO + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, SO)


def zalo_bat():
    return not os.path.exists(CONG_TAC)


def la_chu(u):
    return str((u or {}).get("id")) == str(TK.E.get("OWNER_TELE_ID", ""))


def bao_chu(text):   # nhắn riêng chủ shop
    if TK.E.get("OWNER_TELE_ID"):
        tsend(TK.E["OWNER_TELE_ID"], text)


# ---------------- bảng Sheet ----------------
def bang():
    """Các dòng bảng 11; chưa có bảng → tạo + dòng mẫu."""
    sn = TG.sname(BANG)
    try:
        rs = TG.rows(BANG, fresh=True)
    except SystemExit:
        rs = None
    if rs is None or (not rs and not _doc().get("da_tao_mau")):
        TG.kho("setup", tables={sn: COLS})
        if not TG.rows(BANG, fresh=True):
            TG.kho("add", table=sn, rows=[dict(r) for r in MAU])
        st = _doc(); st["da_tao_mau"] = now().strftime("%Y-%m-%d %H:%M"); _ghi(st)
        rs = TG.rows(BANG, fresh=True)
    return rs


def _sua(r, f):
    TG.kho("update", table=TG.sname(BANG), id=r["_id"], fields=f)
    TG._CACHE.pop(TG.sname(BANG), None)
    r.update(f)


# ---------------- đếm đơn ----------------
def _sp_don(o):
    n = 0
    for p in o.get("sp") or []:
        if p.get("ma"):
            n += sum(sl for _, sl in NH.bung_combo(str(p["ma"]).upper(), int(p.get("sl") or 1)))
    return n


def don_online():
    """{"on:<id>": số SP} mọi đơn online (cache 14 ngày) đã rời kho. Đơn trả / đơn về không tính."""
    out = {}
    for o in NH.orders().values():
        if o.get("tra_tu") or str(o.get("ma_san") or "").endswith("R"):
            continue
        if o.get("gui_dvvc") or o.get("st") in DA_GUI_ST:
            out["on:" + str(o["id"])] = _sp_don(o)
    return out


def ban_le(tu, den):
    """Hoá đơn bán lẻ cửa hàng (Nhanh Open API, bill type 2 mode 2) → {"ch:<id>": số SP}. Không có API → None."""
    try:
        import nhanh_api as NA
        if not NA.co_api():
            return None
        out = {}
        for b in NA.tat_ca("bill/list", {"fromDate": tu, "toDate": den, "type": 2, "modes": [2]}, toi_da=100, sort=False):
            n = sum(int(NA._so(p.get("quantity")) or 0) for p in b.get("products") or [])
            if n > 0:
                out["ch:" + str(b.get("id"))] = n
        return out
    except Exception as e:
        print("bao_bi: đọc hoá đơn bán lẻ lỗi", repr(e)[:150], flush=True)
        return None


BAN_LE = ban_le   # sân thử thay bằng hàm giả


def don_moi(st):
    """→ (danh sách (khoá, loại 'on'|'ch', số SP) chưa trừ, ghi chú). Lần đầu: ghi mốc mọi đơn hiện có, không trừ."""
    hn = now().strftime("%Y-%m-%d")
    ds = dict(don_online())
    ch = BAN_LE((now() - timedelta(days=1)).strftime("%Y-%m-%d"), hn)
    note = "" if ch is not None else "chưa đọc được hoá đơn cửa hàng (Nhanh Open API chưa nối) — chỉ trừ đơn online"
    ds.update(ch or {})
    da = st.setdefault("da_tru", {})
    if not st.get("moc"):
        st["moc"] = now().strftime("%Y-%m-%d %H:%M")
        for k in ds:
            da[k] = hn
        return [], "lần đầu: ghi mốc, đơn từ giờ mới trừ"
    moi = [(k, k[:2], n) for k, n in ds.items() if k not in da]
    for k, _, _ in moi:
        da[k] = hn
    han = (now() - timedelta(days=30)).strftime("%Y-%m-%d")
    st["da_tru"] = {k: v for k, v in da.items() if v >= han}
    return moi, note


def _ap_dung(r, loai):
    a = _bo_dau(r.get("Áp dụng") or "tat ca")
    if "online" in a or "onl" in a:
        return loai == "on"
    if "cua hang" in a or a == "ch":
        return loai == "ch"
    return True


def dung_cho(r, moi):
    dm = _so(r.get("Định mức"))
    if not dm:
        return 0
    theo_sp = "san pham" in _bo_dau(r.get("Tính theo")) or _bo_dau(r.get("Tính theo")) == "sp"
    return dm * sum((n if theo_sp else 1) for _, loai, n in moi if _ap_dung(r, loai))


# ---------------- tin đặt hàng + Zalo ----------------
def tin_dat(rs):
    L = ["Dạ anh ơi, bên em (The ORBIT) cần đặt thêm vật tư đóng gói nha anh:"]
    for r in rs:
        sl = _so(r.get("Số đặt mỗi lần"))
        L.append(f"- {r.get('Vật tư')}: " + (f"{_n(sl)} {r.get('Đơn vị') or ''}".strip() if sl else "anh báo giúp em số lượng mỗi lần đặt"))
    L.append("Anh báo giúp em giá với ngày giao nha. Em cảm ơn anh ạ.")
    return "\n".join(L)


def _sdt(x):
    s = re.sub(r"\D", "", str(x or ""))
    return s if 9 <= len(s) <= 11 else ""


def sdt_dat():   # SĐT Zalo đặt hàng: file cài đặt máy chủ (zalo.env, dự phòng lark.env), không để Sheet / code
    try:
        for line in open(ENV_F, encoding="utf-8"):
            if line.startswith("ZALO_DAT_HANG="):
                return _sdt(line.split("=", 1)[1])
    except OSError:
        pass
    return _sdt(TK.E.get("ZALO_DAT_HANG"))


def luu_sdt(sdt):
    os.makedirs(os.path.dirname(ENV_F), exist_ok=True)
    tmp = ENV_F + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(f"# SĐT Zalo nhận tin đặt vật tư đóng gói (bao_bi.py) — chủ shop đặt bằng /baobi zalo so, {now():%d/%m/%Y %H:%M}\n"
                 f"ZALO_DAT_HANG={sdt}\n")
    os.replace(tmp, ENV_F)


def _loi_os(err):   # lỗi osascript → câu dễ hiểu
    e = err or ""
    if any(k in e for k in ("not allowed", "1002", "-1719", "-25211", "assistive", "Accessibility")):
        return "máy chủ chưa cấp quyền Trợ năng (Accessibility) cho bot"
    if "-1728" in e or "-10814" in e or "Can’t get application" in e or "can't get application" in e.lower():
        return "máy chủ chưa cài Zalo desktop"
    return e.strip()[-200:]


def _chep(text):
    subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True, env=dict(os.environ, LANG="en_US.UTF-8"), timeout=10)


def zalo_gui(sdt, text):
    """Máy chủ (macOS) gõ phím trên Zalo desktop: tìm SĐT → Enter mở chat → dán tin → Enter gửi. → "" nếu ổn, hoặc lý do lỗi.
    Cần: Zalo desktop đăng nhập; quyền Trợ năng (Accessibility) cho tiến trình bot. Kiểm bằng /baobi zalo thu <SĐT của mình>."""
    if sys.platform != "darwin":
        return "máy chủ không phải macOS"
    try:
        _chep(sdt)
        s1 = ('tell application "Zalo" to activate\ndelay 1.5\ntell application "System Events"\n'
              'keystroke "f" using command down\ndelay 0.8\nkeystroke "a" using command down\nkeystroke "v" using command down\n'
              'delay 3\nkey code 36\ndelay 2.5\nend tell')
        r = subprocess.run(["osascript", "-e", s1], capture_output=True, text=True, timeout=40)
        if r.returncode:
            return _loi_os(r.stderr or r.stdout)
        _chep(text)
        s2 = ('tell application "Zalo" to activate\ndelay 0.5\ntell application "System Events"\n'
              'keystroke "v" using command down\ndelay 1\nkey code 36\nend tell')
        r = subprocess.run(["osascript", "-e", s2], capture_output=True, text=True, timeout=30)
        if r.returncode:
            return _loi_os(r.stderr or r.stdout)
        return ""
    except Exception as e:
        return repr(e)[:200]


ZALO_GUI = zalo_gui   # sân thử thay bằng hàm giả


# ---------------- chạy sau mỗi lần đồng bộ ----------------
def chay(send=False):
    rs = bang()
    st = _doc()
    moi, note = don_moi(st)
    hn = now().strftime("%Y-%m-%d")
    log = st.setdefault("dung", {})   # {ngày: {vật tư: SL đã trừ}}
    if note:
        print("bao_bi:", note, flush=True)
    tong = {"on": sum(1 for x in moi if x[1] == "on"), "ch": sum(1 for x in moi if x[1] == "ch")}
    for r in rs:
        ton = _so(r.get("Tồn"))
        if ton is None or not r.get("Vật tư"):
            continue
        d = dung_cho(r, moi)
        ten = str(r["Vật tư"])
        if d:
            ton -= d
            log.setdefault(hn, {})[ten] = log.get(hn, {}).get(ten, 0) + d
        ngay = [(now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(NGAY_TB)]
        co = [x for x in ngay if x in log and x >= str(st.get("moc", ""))[:10]]
        tb = sum(log[x].get(ten, 0) for x in co) / max(len(co), 1) if co else 0
        f = {"Cập nhật": now().strftime("%Y-%m-%d %H:%M"), "Dùng TB/ngày": _n(round(tb, 1)) if tb else ""}
        if d:
            f["Tồn"] = _n(ton)
        f["Còn đủ (ngày)"] = _n(round(ton / tb, 1)) if tb else ""
        if any(str(r.get(k, "")) != str(v) for k, v in f.items() if k != "Cập nhật") or d:
            _sua(r, f)
    st["dung"] = {k: v for k, v in log.items() if k >= (now() - timedelta(days=30)).strftime("%Y-%m-%d")}
    _ghi(st)
    print(f"bao_bi: {tong['on']} đơn online + {tong['ch']} hoá đơn cửa hàng mới đã trừ vật tư", flush=True)
    return nhac(rs, send)


def thap(r):
    ton = _so(r.get("Tồn"))
    if ton is None:
        return False
    mb = _so(r.get("Mức báo"))
    if mb is None:
        tb = _so(r.get("Dùng TB/ngày")) or 0
        mb = tb * NGAY_DU if tb else None
    return mb is not None and ton <= mb


def _luc(x):
    try:
        return datetime.strptime(str(x or "")[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def _da_dat_gan(r):
    """Đã nhắn Zalo / kho báo đã đặt trong 3 ngày, hoặc đã nhắc kho đặt tay trong 1 ngày → chưa nhắc lại."""
    d, n = _luc(r.get("Đã đặt lúc")), _luc(_doc().get("nhac", {}).get(str(r.get("Vật tư"))))
    return bool(d and now() - d < timedelta(days=NGAY_NHAC_LAI)) or bool(n and now() - n < timedelta(days=1))


def nhac(rs, send=False):
    can = [r for r in rs if thap(r) and not _da_dat_gan(r)]
    if not can:
        return []
    out = []
    for sdt, ds in {sdt_dat(): can}.items():
        tin = tin_dat(ds)
        ds_ten = ", ".join(f"{r.get('Vật tư')} (còn {_n(_so(r.get('Tồn')))})" for r in ds)
        if send and not os.path.exists(os.path.join(ROOT, "logs", "bao_bi_gui_ncc")):
            # chủ shop 05/12/2026: đặt hàng qua bot, bot nhắn SẾP tin soạn sẵn để sếp copy đặt (không tự nhắn nhà cung cấp nữa;
            # muốn bot tự nhắn nhà cung cấp lại: tạo file logs/bao_bi_gui_ncc)
            try:
                import sep_hang
                ok = sep_hang.tin_vat_tu(ds_ten, tin)
            except Exception as e:
                print("bao_bi: báo sếp lỗi", repr(e)[:150], flush=True); ok = False
            if ok:
                luc = now().strftime("%Y-%m-%d %H:%M")
                st = _doc()
                for r in ds:
                    _sua(r, {"Đã đặt lúc": luc, "Ghi chú": "đã báo sếp đặt " + luc[5:]})
                    st.setdefault("nhac", {})[str(r.get("Vật tư"))] = luc
                _ghi(st)
                if TK.E.get("CHAT_ID"):
                    tsend(TK.E["CHAT_ID"], f"📦 <b>VẬT TƯ ĐÓNG GÓI SẮP HẾT</b>: {esc(ds_ten)}\n🤖 Bot đã nhắn sếp tin đặt hàng soạn sẵn. "
                          "Hàng về: <code>/baobi nhap tên SL</code>")
                out.append(f"{ds_ten} → đã báo sếp")
                continue
        loi = "chưa có SĐT Zalo đặt hàng" if not sdt else "" if zalo_bat() else "chủ shop đang tắt gửi Zalo tự động"
        if send and not loi:
            loi = ZALO_GUI(sdt, tin)
        if not send:
            out.append(f"sẽ đặt {ds_ten} → Zalo {sdt or '?'}" + (f" ({loi})" if loi else ""))
            continue
        luc = now().strftime("%Y-%m-%d %H:%M")
        st = _doc()
        for r in ds:
            if not loi:
                _sua(r, {"Đã đặt lúc": luc, "Ghi chú": "đã nhắn Zalo " + luc[5:]})
            st.setdefault("nhac", {})[str(r.get("Vật tư"))] = luc
        an = "…" + sdt[-3:] if sdt else "?"
        if not loi and not st.get("zalo_da_gui"):   # lần đầu gửi thật → chủ shop kiểm đúng người
            st["zalo_da_gui"] = luc
            bao_chu(f"📲 Em vừa nhắn Zalo đặt vật tư <b>lần đầu</b> tới số {esc(an)}:\n<i>{esc(tin)}</i>\n"
                    "Anh mở Zalo shop kiểm giúp em tin đã tới đúng người chưa. Sai → nhắn em <code>/baobi zalo tat</code>.")
        if loi and zalo_bat() and st.get("loi_bao", {}).get(loi) != luc[:10]:   # thiếu gì để gửi → báo chủ shop 1 lần/ngày
            st.setdefault("loi_bao", {})[loi] = luc[:10]
            cach = {"chưa có SĐT Zalo đặt hàng": "nhắn riêng em <code>/baobi zalo so 09xxxxxxxx</code>",
                    "máy chủ chưa cấp quyền Trợ năng (Accessibility) cho bot":
                        "trên máy chủ mở System Settings › Privacy &amp; Security › Accessibility, bật cho mục bot "
                        "(python / osascript / Terminal) — máy có hiện bảng hỏi thì bấm cho phép",
                    "máy chủ chưa cài Zalo desktop": "cài Zalo desktop trên máy chủ và đăng nhập Zalo shop"}.get(
                        loi, "kiểm Zalo desktop trên máy chủ còn đăng nhập không")
            bao_chu(f"⚠️ Em chưa nhắn Zalo đặt vật tư được: <b>{esc(loi)}</b>.\nCách sửa: {cach}.\n"
                    "Tạm thời em đã đưa tin soạn sẵn vào nhóm Kho cho người trực gửi tay.")
        _ghi(st)
        if not loi:
            t = (f"📦 <b>VẬT TƯ ĐÓNG GÓI SẮP HẾT</b>: {esc(ds_ten)}\n🤖 Bot đã nhắn Zalo đặt hàng (số {esc(an)}):\n"
                 f"<i>{esc(tin)}</i>\nHàng về: <code>/baobi nhap tên SL</code>")
        else:
            t = (f"📦 <b>VẬT TƯ ĐÓNG GÓI SẮP HẾT</b>: {esc(ds_ten)}\n⚠️ Bot chưa gửi Zalo được ({esc(loi)}) → người trực "
                 + (f"mở Zalo người đặt hàng (số {esc(an)})" if sdt else "nhắn người đặt hàng")   # không đưa đủ số vào nhóm
                 + f", gửi tin dưới:\n<code>{esc(tin)}</code>\nĐặt xong: <code>/baobi dadat tên</code> (hoặc <code>/baobi dadat het</code>)"
                 " để bot không nhắc lại · hàng về: <code>/baobi nhap tên SL</code>")
        if TK.E.get("CHAT_ID"):
            tsend(TK.E["CHAT_ID"], t)
        out.append(f"{ds_ten} → " + ("đã nhắn Zalo" if not loi else f"nhắc kho ({loi})"))
    return out


# ---------------- lệnh /baobi ----------------
def tim(rs, ten):
    k = _bo_dau(ten)
    ra = [r for r in rs if _bo_dau(r.get("Vật tư")) == k] or [r for r in rs if k and k in _bo_dau(r.get("Vật tư"))]
    return ra


def xem(rs):
    L = ["📦 <b>BAO BÌ ĐÓNG GÓI</b> (bảng 11 · trừ theo đơn đã gửi)"]
    for r in rs:
        if not r.get("Vật tư"):
            continue
        ton = _so(r.get("Tồn"))
        if ton is None:
            L.append(f"• {esc(r['Vật tư'])}: <i>chưa có tồn</i> — kho đếm rồi <code>/baobi kiem {esc(r['Vật tư'])} SL</code>")
            continue
        con = r.get("Còn đủ (ngày)")
        L.append(f"{'🔴' if thap(r) else '•'} {esc(r['Vật tư'])}: {_n(ton)} {esc(r.get('Đơn vị') or '')}"
                 + (f" · ~{esc(con)} ngày" if con not in ("", None) else "")
                 + (f" · đã đặt {esc(str(r.get('Đã đặt lúc'))[5:16])}" if r.get("Đã đặt lúc") else ""))
    L.append("Lệnh: <code>/baobi nhap túi 500</code> (hàng về, cộng tồn) · <code>/baobi kiem tag 320</code> (đếm lại)")
    sdt = sdt_dat()
    L.append("Gửi Zalo đặt hàng tự động: " + ("BẬT" if zalo_bat() else "TẮT")
             + (f" · số …{sdt[-3:]}" if sdt else " · chưa có số (chủ shop nhắn riêng bot: /baobi zalo so SĐT)"))
    return "\n".join(L)


def cmd(m, arg):
    chat, u = m["chat"]["id"], m.get("from") or {}
    rep = lambda s: tsend(chat, s, reply_to=m["message_id"])  # noqa: E731
    a = arg.split()
    rs = bang()
    if not a:
        return rep(xem(rs))
    k = _bo_dau(a[0])
    if k == "zalo":
        if not la_chu(u):
            return rep("Chỉ chủ shop cài / bật / tắt Zalo đặt hàng.")
        if len(a) > 1 and _bo_dau(a[1]) == "so":
            return rep("🔒 Số Zalo đặt hàng anh nhắn riêng em nha: mở chat riêng với bot rồi gõ <code>/baobi zalo so SĐT</code> "
                       "(số không lưu khi gõ trong nhóm). Tin vừa rồi anh xoá giúp em.")
        return zalo(a, u, rep)
    if k == "dadat" and len(a) >= 2:
        ra = [r for r in rs if thap(r)] if _bo_dau(" ".join(a[1:])) in ("het", "tat ca") else tim(rs, " ".join(a[1:]))
        if not ra:
            return rep("Không thấy vật tư đó (hoặc không có vật tư nào sắp hết).")
        for r in ra:
            _sua(r, {"Đã đặt lúc": now().strftime("%Y-%m-%d %H:%M"), "Ghi chú": f"kho đã đặt {now():%d/%m} {TK.ten(u)}"})
        return rep("✅ Ghi đã đặt: " + ", ".join(esc(r["Vật tư"]) for r in ra) + f" — bot không nhắc lại {NGAY_NHAC_LAI} ngày.")
    if k in ("nhap", "kiem") and len(a) >= 3 and _so(a[-1]) is not None:
        ten, sl = " ".join(a[1:-1]), _so(a[-1])
        ra = tim(rs, ten)
        if len(ra) != 1:
            return rep(f"Không rõ vật tư <b>{esc(ten)}</b>" + (": khớp " + ", ".join(esc(r['Vật tư']) for r in ra) if ra else "")
                       + ". Tên trong bảng: " + ", ".join(esc(r.get("Vật tư")) for r in rs if r.get("Vật tư")))
        r = ra[0]
        cu = _so(r.get("Tồn")) or 0
        moi = cu + sl if k == "nhap" else sl
        f = {"Tồn": _n(moi), "Cập nhật": now().strftime("%Y-%m-%d %H:%M")}
        if k == "nhap":
            f.update({"Đã đặt lúc": "", "Ghi chú": f"hàng về +{_n(sl)} {now():%d/%m} {TK.ten(u)}"})
        else:
            f["Ghi chú"] = f"kho đếm {_n(sl)} {now():%d/%m} {TK.ten(u)}"
        _sua(r, f)
        return rep(f"✅ {esc(r['Vật tư'])}: {_n(cu)} → <b>{_n(moi)}</b> " + esc(r.get("Đơn vị") or "")
                   + (" (hàng về)" if k == "nhap" else " (kho đếm lại)"))
    return rep("Dùng: <code>/baobi</code> · <code>/baobi nhap túi 500</code> · <code>/baobi kiem tag 320</code> · "
               "<code>/baobi dadat túi</code>")


def zalo(a, u, rep):   # /baobi zalo … (chủ shop)
    v = _bo_dau(a[1]) if len(a) > 1 else ""
    so = _sdt("".join(a[2:])) if len(a) > 2 else ""
    if v == "so":
        if not so:
            return rep("Dùng: <code>/baobi zalo so 09xxxxxxxx</code> (SĐT Zalo người nhận đặt vật tư).")
        cu = sdt_dat()
        luu_sdt(so)
        return rep(f"✅ Đã lưu số Zalo đặt hàng …{so[-3:]}" + (f" (thay số cũ …{cu[-3:]})" if cu and cu != so else "")
                   + " vào file cài đặt máy chủ. Vật tư sắp hết em sẽ tự nhắn số này"
                   + ("." if zalo_bat() else " khi anh bật lại: <code>/baobi zalo bat</code>."))
    if v == "bat":
        if os.path.exists(CONG_TAC):
            os.remove(CONG_TAC)
        return rep("✅ Đã BẬT gửi Zalo đặt vật tư tự động." + ("" if sdt_dat() else " Còn thiếu số: <code>/baobi zalo so SĐT</code>."))
    if v == "tat":
        os.makedirs(os.path.dirname(CONG_TAC), exist_ok=True)
        open(CONG_TAC, "w").write(f"{TK.ten(u)} {now():%Y-%m-%d %H:%M}\n")
        return rep("⏸ Đã TẮT gửi Zalo tự động — vật tư sắp hết em đưa tin soạn sẵn vào nhóm Kho. Bật lại: <code>/baobi zalo bat</code>.")
    if v == "thu" and so:
        loi = ZALO_GUI(so, "Tin thử từ bot kho The ORBIT: máy chủ gửi Zalo đặt vật tư đóng gói. Thấy tin này là gửi được.")
        return rep(f"✅ Em đã gõ gửi tin thử tới Zalo …{so[-3:]}. Anh kiểm số đó nhận đúng chữ chưa." if not loi
                   else f"❌ Gửi thử lỗi: {esc(loi)}")
    sdt = sdt_dat()
    return rep("Zalo đặt vật tư: " + ("BẬT" if zalo_bat() else "TẮT") + (f" · số …{sdt[-3:]}" if sdt else " · chưa có số")
               + "\n<code>/baobi zalo so SĐT</code> · <code>/baobi zalo thu SĐT</code> · <code>/baobi zalo tat</code> | <code>bat</code>")


def cmd_rieng(m, arg):   # nhắn riêng bot: chỉ chủ shop, chỉ phần Zalo (số đặt hàng không lộ trong nhóm)
    chat, u = m["chat"]["id"], m.get("from") or {}
    rep = lambda s: tsend(chat, s, reply_to=m["message_id"])  # noqa: E731
    a = arg.split()
    if not la_chu(u):
        return rep("/baobi dùng trong nhóm Kho.")
    if not a or _bo_dau(a[0]) != "zalo":
        a = ["zalo"] + ([] if not a else a)
    return zalo(a, u, rep)


TK.EXT_CMDS["/baobi"] = cmd
TK.EXT_PRIV["/baobi"] = cmd_rieng
TK.EXT_NHOM["/baobi"] = ("CHAT_ID",)

if __name__ == "__main__":
    import lark as Lk
    TK.init(Lk.load_env(), start_worker=False)
    a = sys.argv[1:] or ["help"]
    if a[0] == "chay":
        for x in chay("--send" in a):
            print(x)
    elif a[0] == "xem":
        print(re.sub(r"<[^>]+>", "", xem(bang())))
    else:
        print(__doc__)
