#!/usr/bin/env python3
"""BIÊN BẢN — agent soát việc bị bỏ không xử lý (chủ shop chốt 07/12/2026).

"Đơn nào hoặc ticket nào thiếu / bị fail mà nhân viên không xử lý → biên bản 50k (+ chi phí xử lý đơn đó nếu có)."

LỊCH SOÁT (chủ shop chốt):
  • KHO: 18h, 1 lần/ngày                              → báo nhóm Kho, ghi tên người kho có lịch làm hôm đó
  • CS : cuối mỗi ca — 16h (ca 10–16h) và 22h (ca 16–22h) → báo nhóm Đổi trả CS-Kho, ghi tên người trong ca vừa xong
  Tên + id Telegram lấy từ lịch ca (~/orbit-runtime/lich/ca.json do bot HCNS ghi). Kiện hoàn THIẾU ghi người ở
  canh_bao.json "kien_thieu_tag". Lịch ca trống → vẫn lập, ghi "chưa có lịch ca" để chủ shop chỉ người.

SOÁT GÌ (bật/tắt từng nguồn ở canh_bao.json → "bien_ban" → "nguon"):
  ticket      ticket quá hạn bước hiện tại (hạn ở "ticket_han_gio"); bước nhóm kho → Kho, nhóm doitra → CS.
              KHÔNG tính bước chờ người ngoài / chờ chủ shop ("bo_buoc") và kiện tráo đã đủ ảnh + video (việc của bot).
  nhap_hoan   kiện hoàn nguyên vẹn kho đã nhận quá "nhap_hoan_ngay" ngày mà Nhanh chưa nhập hoàn        (Kho)
  huy_sau_in  đơn huỷ sau khi in từ hôm trước mà kho chưa rút kiện / chưa /giulai                        (Kho)
  don_chua_di đơn đã in từ hôm qua trở về trước ("don_chua_di_ngay" ngày), có MVĐ, tới 18h hôm nay kho vẫn chưa
              quét giao, sàn chưa ghi nhận lấy                                                             (Kho)

BIÊN BẢN: mỗi lần = "phat" (50.000đ) + cột "Tổng chi phí shop" của ticket (chi phí chỉ cộng ở LẦN 1). Bot TỰ LẬP, ghi
bảng "BB · BIÊN BẢN", báo nhóm + nhắn chủ shop kèm nút ❌ Huỷ.
TRIỆT ĐỂ (chủ shop chốt 07/12/2026): việc đã có biên bản mà hôm sau VẪN TREO thì lập tiếp LẦN 2, hôm sau nữa LẦN 3…
mỗi ngày 1 lần cho tới khi xử lý xong ("lap_lai_ngay": 1 = mỗi ngày; N = cách N ngày; 0 = chỉ 1 lần). Lần sau ghi tên
người trong ca của NGÀY ĐÓ. Chủ shop HUỶ biên bản mới nhất của 1 việc = dừng lập tiếp cho việc đó.

CÔNG TẮC: mặc định XEM TRƯỚC — bot chỉ nhắn chủ shop danh sách SẼ lập, không ghi sổ, không báo nhóm.
  /bienban bat   → lập thật từ lượt kế tiếp (việc đã quá hạn từ trước ngày bật: cho 1 ngày dọn rồi mới tính)
  /bienban tat   → về xem trước
  /bienban       → sổ tháng này theo người        /bienban huy BB0003 → huỷ 1 biên bản (chỉ chủ shop)

CLI:
  python3 tools/bien_ban.py kho [--send]     # lịch 18:05
  python3 tools/bien_ban.py cs  [--send]     # lịch 16:00 và 22:00
  python3 tools/bien_ban.py ds               # sổ tháng này
"""
import json, os, re, sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orbit_tg as TG  # noqa: E402
import ticket as TK  # noqa: E402

BANG = "BB · BIÊN BẢN"
COLS = ["Mã", "Ngày", "Lượt", "Bộ phận", "Người", "Việc", "Mã đơn / ticket", "Bằng chứng", "Phạt", "Chi phí xử lý", "Tổng",
        "Trạng thái", "Huỷ bởi", "Khoá"]
HL, HUY = "Hiệu lực", "Đã huỷ"
BAT_F = os.path.join(TK.ROOT, "logs", "bien_ban_bat")   # có file = lập thật; nội dung = ngày bật (YYYY-MM-DD)
LICH_CA = os.path.expanduser(os.environ.get("ORBIT_LICH_CA", "~/orbit-runtime/lich/ca.json"))
MAC_DINH = {"phat": 50000, "lap_lai_ngay": 1, "don_chua_di_ngay": 7, "khung_cs": {"Ca 1": "10-16", "Ca 2": "16-22"},
            "bo_buoc": ["Chờ duyệt", "Chờ sàn trả lời", "Chờ ĐVVC trả lời"],
            "nguon": {"ticket": True, "nhap_hoan": True, "huy_sau_in": True, "don_chua_di": True}}
esc, tsend = TK.esc, TK.tsend


def cfg():
    try:
        c = json.load(open(os.path.join(TK.ROOT, "knowledge", "canh_bao.json"), encoding="utf-8"))
    except Exception:
        c = {}
    out = dict(MAC_DINH)
    out.update({k: v for k, v in (c.get("bien_ban") or {}).items() if not k.startswith("_")})
    out["nguon"] = {**MAC_DINH["nguon"], **(out.get("nguon") or {})}
    out["thieu"] = c.get("kien_thieu_tag") or []
    return out


def ngay_bat():
    """'' = đang xem trước; 'YYYY-MM-DD' = ngày chủ shop bật lập thật."""
    try:
        return (open(BAT_F).read().strip() or TK.today())[:10]
    except Exception:
        return ""


# ---------------------------------------------------------------- lịch ca → người chịu biên bản
def _ca():
    try:
        return json.load(open(LICH_CA))
    except Exception:
        return {}


def _id(ng, t):
    """id Telegram theo tên: đúng tên, hoặc DUY NHẤT 1 người có chữ cuối tên trùng."""
    if ng.get(t):
        return ng[t]
    c = {i for k, i in ng.items() if i and k.split() and t.split() and k.split()[-1].lower() == t.split()[-1].lower()}
    return c.pop() if len(c) == 1 else None


def nguoi_cs(luc):
    """(tên ca, [(tên, id)]) — ca CSKH VỪA KẾT THÚC lúc `luc` (soát 16h → ca 10–16h; soát 22h → ca 16–22h)."""
    d, t = _ca(), luc - timedelta(minutes=1)
    khung = (d.get("khung") or {}).get("CSKH") or cfg()["khung_cs"]
    ca = next((k for k, v in khung.items() if int(v.split("-")[0]) <= t.hour < int(v.split("-")[1])), None)
    ten_ = (((d.get("lich") or {}).get("CSKH") or {}).get(t.strftime("%Y-%m-%d")) or {}).get(ca) or []
    ng = d.get("nguoi") or {}
    return ca, [(x, _id(ng, x)) for x in dict.fromkeys(ten_)]


def nguoi_kho(luc):
    """[(tên, id)] — mọi người kho có lịch làm trong ngày `luc` (kho soát 1 lần lúc 18h)."""
    d = _ca()
    lich = ((d.get("lich") or {}).get("Kho") or {}).get(luc.strftime("%Y-%m-%d")) or {}
    ng = d.get("nguoi") or {}
    return [(x, _id(ng, x)) for x in dict.fromkeys(x for ca in lich.values() for x in (ca or []))]


def nguoi_thieu():
    ng = _ca().get("nguoi") or {}
    return [(x, _id(ng, x)) for x in cfg()["thieu"]]


def _tag(ds):
    return ", ".join(f'<a href="tg://user?id={i}">{esc(t)}</a>' if i else f"<b>{esc(t)}</b>" for t, i in ds)


# ---------------------------------------------------------------- các nguồn việc bị bỏ
def vp_ticket(bp):
    c, out = cfg(), []
    for r, gio, b in TK.qua_han():
        st = r.get("Trạng thái")
        if st in c["bo_buoc"] or ("kho" if b.get("nhom") == "kho" else "cs") != bp:
            continue
        tt, rieng = r.get("Tình trạng hàng hoàn"), None
        if st == "Chờ khiếu nại sàn":
            if tt == TK.XAU[1]:      # kiện tráo: đủ ảnh + video thì khiếu nại là việc của BOT, không phải của kho
                import khieu_nai as KN
                if not KN.thieu_trao(r):
                    continue
            elif tt == TK.XAU[2]:    # kiện thiếu: người phụ trách riêng (chủ shop 07/12/2026)
                rieng = nguoi_thieu() or None
        vao = TK.vao_buoc(r)
        out.append({"key": f"tk:{r['ID']}:{st}", "rieng": rieng, "chi_phi": TK.tien(r.get("Tổng chi phí shop")),
                    "viec": f"Ticket {r['ID']} quá hạn bước “{st}” — {b.get('viec') or 'chưa xử lý'}",
                    "ma": f"{r.get('Mã đơn') or '?'} · {r['ID']}",
                    "bc": f"vào bước {vao:%d/%m %H:%M}, hạn {b.get('gio')} giờ, đã chờ {int(gio)} giờ",
                    "han": vao + timedelta(hours=float(b.get("gio") or 24))})
    return out


def vp_nhap_hoan():
    import nhap_hoan as NHH
    if not NHH.NH.meta():
        return []
    ngay = int(NHH._cau_hinh().get("nhap_hoan_ngay") or 1)
    han = (datetime.now() - timedelta(days=ngay)).strftime("%Y-%m-%d")
    N, bd, out = NHH.Nhanh(), NHH._bat_dau(), []
    for r in TG.rows(TK.HOAN, fresh=True):
        d = str(r.get("Ngày") or "")[:10]
        if r.get(NHH.COT) or not r.get("Người nhận") or d < bd or d > han or NHH._xau(r) or NHH.tt_tay(r):
            continue
        ok, ly = N.da_nhap(r.get("MVĐ"), r.get("Đơn Nhanh"))
        if ok is False:
            out.append({"key": f"nh:{r.get('MVĐ')}", "rieng": None, "chi_phi": 0,
                        "viec": "Kiện hoàn nguyên vẹn chưa nhập hoàn trên Nhanh", "ma": str(r.get("MVĐ")),
                        "bc": f"kho nhận {d[8:10]}/{d[5:7]}, quá {ngay} ngày, Nhanh chưa có phiếu nhập trả",
                        "han": datetime.strptime(d, "%Y-%m-%d") + timedelta(days=ngay + 1)})
    return out


def vp_huy_sau_in():
    import xuat_kho as XK
    if not XK.NH.meta():
        return []
    XK.huy_cap_nhat()
    hn, out = TK.today(), []
    for oid, x in XK.HUY.items():
        if x.get("giu") or x.get("quet") or str(x.get("huy") or hn) >= hn:
            continue
        out.append({"key": f"hsi:{oid}", "rieng": None, "chi_phi": 0,
                    "viec": "Đơn huỷ sau khi in: kho chưa rút kiện / chưa /giulai",
                    "ma": str(x.get("ma")) + (f" · {x['ma_san']}" if x.get("ma_san") else ""),
                    "bc": f"đơn huỷ {x['huy'][8:10]}/{x['huy'][5:7]}, tới nay kho chưa xác nhận giữ kiện",
                    "han": datetime.strptime(x["huy"], "%Y-%m-%d") + timedelta(days=1)})
    return out


def vp_don_chua_di():
    import xuat_kho as XK
    if not XK.NH.meta():
        return []
    s, hn0 = XK.st(), datetime.strptime(TK.today(), "%Y-%m-%d")
    lui = max(1, int(cfg().get("don_chua_di_ngay") or 1))
    ngay_ = [(hn0 - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(lui + 1)]   # [hôm nay, hôm qua, …]
    kq = {n: XK.tinh(n) for n in ngay_ if n in s or n == ngay_[0]}
    out, co = [], set()
    for i, n in enumerate(ngay_[1:], 1):          # từ hôm qua lùi dần: đơn in ngày n mà tới giờ vẫn chưa đi
        if n not in kq:
            continue
        # kho đã quét giao ở bất kỳ ngày nào SAU ngày in → không tính
        da_quet = {g.get("id") for m in ngay_[:i] if m in kq for g in kq[m][2]["giao"].values() if g.get("id")}
        for x in kq[n][0].values():
            for o in x["chua_di"]:
                if o["id"] in da_quet or o["id"] in co:
                    continue
                co.add(o["id"])
                out.append({"key": f"dcd:{o['id']}", "rieng": None, "chi_phi": 0,
                            "viec": "Đơn đã in, tới 18h hôm nay chưa giao shipper",
                            "ma": str(XK.ma(o)) + (f" · {o['ma_san']}" if o.get("ma_san") and o.get("mvd") else ""),
                            "bc": f"trong danh sách in {n[8:10]}/{n[5:7]} (đã {i} ngày), kho chưa quét /giao, sàn chưa ghi nhận ĐVVC lấy",
                            "han": datetime.strptime(n, "%Y-%m-%d") + timedelta(days=1)})
    return out


def vi_pham(bp):
    ng, out = cfg()["nguon"], []
    for ten_, fn, ai in (("ticket", lambda: vp_ticket(bp), ("kho", "cs")), ("nhap_hoan", vp_nhap_hoan, ("kho",)),
                         ("huy_sau_in", vp_huy_sau_in, ("kho",)), ("don_chua_di", vp_don_chua_di, ("kho",))):
        if not ng.get(ten_) or bp not in ai:
            continue
        try:
            out += fn()
        except Exception as e:   # 1 nguồn lỗi không làm hỏng cả lượt soát; không lập biên bản từ dữ liệu không chắc
            print(f"bien_ban: nguồn {ten_} lỗi — bỏ qua lượt này:", e, flush=True)
    return out


# ---------------------------------------------------------------- sổ
def rows():
    try:
        return [r for r in TG.rows(BANG, fresh=True) if r.get("Mã")]
    except (Exception, SystemExit):  # bảng BB chưa tạo (chưa bật lập thật) = sổ rỗng; TG.kho thoát bằng sys.exit
        return []


def _ma_moi(rs, them=0):
    n = max([int(m[1]) for r in rs if (m := re.search(r"(\d+)$", str(r.get("Mã") or "")))] or [0])
    return f"BB{n + 1 + them:04d}"


def can_lap(v, rs, bat, luc=None):
    """(khoá để ghi, [biên bản trước của việc này]) nếu việc `v` được lập ở lượt này; ('', …) nếu không."""
    luc = luc or datetime.now()
    cu = sorted((r for r in rs if str(r.get("Khoá") or "").split("#")[0] == v["key"]),
                key=lambda r: (str(r.get("Ngày") or ""), str(r.get("Mã") or "")))
    lap = int(cfg().get("lap_lai_ngay") or 0)
    if cu:
        moi = cu[-1]
        han = (luc - timedelta(days=lap)).strftime("%Y-%m-%d")
        # 0 = chỉ 1 lần · chủ shop đã huỷ biên bản mới nhất = dừng việc này · chưa đủ N ngày từ lần trước = chưa lập tiếp
        if not lap or moi.get("Trạng thái") == HUY or str(moi.get("Ngày") or "")[:10] > han:
            return "", cu
    if bat:   # việc quá hạn từ TRƯỚC ngày bật: cho 1 ngày dọn tồn rồi mới tính
        b0 = datetime.strptime(bat, "%Y-%m-%d")
        if v["han"] < b0 and luc < b0 + timedelta(days=1):
            return "", cu
    return v["key"] + (f"#{len(cu) + 1}" if cu else ""), cu


def soat(bp, luc=None, send=False):
    """Một lượt soát. Trả danh sách biên bản mới (dòng sổ)."""
    luc = luc or datetime.now()
    c, bat = cfg(), ngay_bat()
    if bp == "kho":
        luot, ca_ng, chat = "Kho 18h", nguoi_kho(luc), str(TK.E.get("CHAT_ID") or "")
    else:
        ca, ca_ng = nguoi_cs(luc)
        luot, chat = f"CS {ca or 'ngoài ca'}", TK.tchat()
    rs, moi = rows(), []
    for v in vi_pham(bp):
        k, cu = can_lap(v, rs + moi, bat, luc)
        if not k:
            continue
        ng = v["rieng"] or ca_ng
        cp = v["chi_phi"] if not cu else 0   # chi phí xử lý chỉ cộng 1 lần cho 1 việc
        viec = v["viec"]
        if cu:   # hôm trước đã có biên bản mà vẫn treo → lần 2, 3…
            d0 = str(cu[0].get("Ngày") or "")
            viec += f" — LẦN {len(cu) + 1}: vẫn chưa xử lý từ {cu[0].get('Mã')} ({d0[8:10]}/{d0[5:7]})"
        don = sum(TK.tien(r.get("Tổng")) for r in cu if r.get("Trạng thái") != HUY) + c["phat"] + cp
        moi.append({"Mã": _ma_moi(rs, len(moi)), "Ngày": luc.strftime("%Y-%m-%d"), "Lượt": luot,
                    "Bộ phận": "Kho" if bp == "kho" else "CS", "Người": ", ".join(t for t, _ in ng) or "(chưa có lịch ca)",
                    "Việc": viec, "Mã đơn / ticket": v["ma"], "Bằng chứng": v["bc"], "Phạt": c["phat"],
                    "Chi phí xử lý": cp, "Tổng": c["phat"] + cp, "Trạng thái": HL, "Huỷ bởi": "", "Khoá": k,
                    "_ng": ng, "_lan": len(cu) + 1, "_don": don})
    if not moi:
        print(f"bien_ban {luot}: không có việc nào bị bỏ")
        return []

    def dong(r):
        return (f"<b>{esc(r['Mã'])}</b> · {esc(r['Việc'])}\n   🧾 {esc(r['Mã đơn / ticket'])} · 🔎 {esc(r['Bằng chứng'])}\n"
                f"   👤 {_tag(r['_ng']) or '<b>(chưa có lịch ca — chủ shop chỉ người)</b>'} · 💸 {TK.vnd(r['Phạt'])}"
                + (f" + chi phí {TK.vnd(r['Chi phí xử lý'])} = <b>{TK.vnd(r['Tổng'])}</b>" if r["Chi phí xử lý"] else "")
                + (f"\n   🔁 lần {r['_lan']} · việc này cộng dồn <b>{TK.vnd(r['_don'])}</b>" if r["_lan"] > 1 else ""))
    tong = sum(r["Tổng"] for r in moi)
    lai = sum(1 for r in moi if r["_lan"] > 1)
    con = (" Việc nào còn treo thì mai bot lập tiếp." if int(c.get("lap_lai_ngay") or 0) else "")
    than = "\n\n".join(dong(r) for r in moi[:25]) + (f"\n\n… còn {len(moi) - 25} biên bản nữa (/bienban)" if len(moi) > 25 else "")
    dau = f"📝 <b>BIÊN BẢN — {luot} {luc:%d/%m}</b>: {len(moi)} việc không xử lý · tổng {TK.vnd(tong)}"
    if lai:
        dau += f"\n🔁 {lai} việc đã có biên bản từ hôm trước mà vẫn treo"
    if not bat:
        t = ("👀 <b>XEM TRƯỚC</b> (chưa ghi sổ, chưa báo nhóm — gõ <code>/bienban bat</code> để lập thật)\n" + dau + "\n\n" + than)
        print(re.sub(r"<[^>]+>", "", t))
        if send:
            for u in TK.duyet_ids():
                tsend(u, t)
        return moi
    print(re.sub(r"<[^>]+>", "", dau + "\n\n" + than))
    if send:
        TG.kho("setup", tables={TG.sname(BANG): COLS})
        TG.kho("add", table=TG.sname(BANG), rows=[{k: v for k, v in r.items() if not k.startswith("_")} for r in moi])
        TG._CACHE.pop(TG.sname(BANG), None)
        if chat:
            tsend(chat, dau + "\n\n" + than + "\n\nThấy không đúng: báo chủ shop để huỷ." + con + " Sổ tháng này: /bienban")
        nut = [[{"text": f"❌ Huỷ {r['Mã']}", "callback_data": f"bb:huy:{r['Mã']}"}] for r in moi[:25]]
        for u in TK.duyet_ids():
            tsend(u, dau + "\n\n" + than + "\n\nBot đã ghi sổ và báo nhóm. Biên bản nào sai anh bấm huỷ (huỷ = dừng lập tiếp việc đó):", nut)
    return moi


def huy(ma, ai):
    """Chủ shop huỷ 1 biên bản. Trả câu kết quả."""
    r = next((x for x in rows() if str(x.get("Mã")).upper() == str(ma).upper()), None)
    if not r:
        return f"Không có biên bản {ma}"
    if r.get("Trạng thái") == HUY:
        return f"{r['Mã']} đã huỷ từ trước ({r.get('Huỷ bởi')})"
    TG.kho("update", table=TG.sname(BANG), id=r["_id"], fields={"Trạng thái": HUY, "Huỷ bởi": f"{ai} {TK.now()}"})
    TG._CACHE.pop(TG.sname(BANG), None)
    chat = str(TK.E.get("CHAT_ID") or "") if r.get("Bộ phận") == "Kho" else TK.tchat()
    if chat:
        tsend(chat, f"↩️ Biên bản <b>{esc(r['Mã'])}</b> đã được chủ shop huỷ — {esc(r.get('Việc'))} ({esc(r.get('Người'))}).")
    return f"Đã huỷ {r['Mã']}"


def so_thang(thang=None):
    thang = thang or datetime.now().strftime("%Y-%m")
    rs = [r for r in rows() if str(r.get("Ngày") or "").startswith(thang)]
    hl = [r for r in rs if r.get("Trạng thái") != HUY]
    L = [f"📝 <b>SỔ BIÊN BẢN tháng {thang[5:]}/{thang[:4]}</b>: {len(hl)} hiệu lực · {TK.vnd(sum(TK.tien(r.get('Tổng')) for r in hl))}"
         + (f" · {len(rs) - len(hl)} đã huỷ" if len(rs) > len(hl) else "")
         + ("" if ngay_bat() else "\n<i>Đang XEM TRƯỚC: bot chưa lập thật (chủ shop gõ /bienban bat).</i>")]
    gom = {}
    for r in hl:
        gom.setdefault((r.get("Bộ phận"), r.get("Người")), []).append(r)
    for (bp, ng), xs in sorted(gom.items(), key=lambda kv: -sum(TK.tien(r.get("Tổng")) for r in kv[1])):
        L.append(f"\n👤 <b>{esc(ng)}</b> ({esc(bp)}): {len(xs)} biên bản · {TK.vnd(sum(TK.tien(r.get('Tổng')) for r in xs))}")
        L.extend(f"   • {esc(r['Mã'])} {esc(str(r.get('Ngày'))[8:10])}/{esc(str(r.get('Ngày'))[5:7])} — {esc(str(r.get('Việc'))[:70])}"
                 for r in xs[-8:])
    return "\n".join(L)


# ---------------------------------------------------------------- lệnh + nút
def cmd(m, arg):
    chat, u = m["chat"]["id"], m.get("from") or {}
    a = (arg or "").split()
    chu = str(u.get("id")) in TK.duyet_ids()
    if a and a[0].lower() in ("bat", "tat", "huy"):
        if not chu:
            return tsend(chat, "Chỉ chủ shop bật / tắt / huỷ biên bản.", reply_to=m["message_id"])
        if a[0].lower() == "bat":
            os.makedirs(os.path.dirname(BAT_F), exist_ok=True)
            open(BAT_F, "w").write(TK.today())
            return tsend(chat, "✅ Đã bật: bot TỰ LẬP biên bản từ lượt soát kế tiếp (Kho 18h · CS 16h và 22h). "
                               "Việc đã quá hạn từ trước hôm nay được 1 ngày để dọn rồi mới tính. "
                               "Việc đã có biên bản mà hôm sau vẫn treo thì lập tiếp mỗi ngày tới khi xong.")
        if a[0].lower() == "tat":
            if os.path.exists(BAT_F):
                os.remove(BAT_F)
            return tsend(chat, "⏸ Đã tắt: bot chỉ gửi chủ shop bản XEM TRƯỚC, không ghi sổ, không báo nhóm.")
        if len(a) < 2:
            return tsend(chat, "Gõ <code>/bienban huy BB0003</code>", reply_to=m["message_id"])
        return tsend(chat, esc(huy(a[1], TK.ten(u))), reply_to=m["message_id"])
    tsend(chat, so_thang())


def on_cb(cq, p):
    if str(cq["from"]["id"]) not in TK.duyet_ids():
        return TK.answer(cq, "Chỉ chủ shop huỷ biên bản", alert=True)
    if len(p) > 2 and p[1] == "huy":
        kq = huy(p[2], TK.ten(cq["from"]))
        TK.answer(cq, kq)
        tsend(cq["message"]["chat"]["id"], "↩️ " + esc(kq))


TK.EXT_CMDS["/bienban"] = cmd
TK.EXT_PRIV["/bienban"] = cmd
TK.EXT_CB["bb"] = on_cb

if __name__ == "__main__":
    import lark as Lk
    TK.init(Lk.load_env(), start_worker=False)
    a = sys.argv[1:] or ["help"]
    send = "--send" in a
    if a[0] in ("kho", "cs"):
        soat(a[0], send=send)
    elif a[0] == "ds":
        print(re.sub(r"<[^>]+>", "", so_thang()))
    else:
        print(__doc__)
