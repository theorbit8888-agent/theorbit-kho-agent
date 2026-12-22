#!/usr/bin/env python3
"""BOT TỰ TẠO PHIẾU NHẬP KHO TRÊN NHANH KHI KHO BÁO HÀNG VỀ (chủ shop chốt 01/12/2026).

Kho gõ /hangve (NCC: … · Kho: Q2 · SKU bill thực-tế lỗi) → bot ghi bảng 03 như cũ → bot mở Chrome riêng (hồ sơ nhanh.py) làm
như kho làm tay: Kho hàng › Xuất nhập kho › Thêm mới › NHẬP KHO (nhanh.vn/inventory/bill/import2):
  Kho hàng = KHO TỔNG - CN QUẬN 2 · Loại nhập hàng = Nhà cung cấp · Nhà cung cấp = đúng NCC kho báo
  · từng SKU: gõ SKU + Enter (Nhanh tự điền giá nhập), sửa SL = thực tế − lỗi · Ghi chú "Nhập hàng ngày dd/mm/yyyy" · Lưu
→ nhập số phiếu vào tin hàng về như kho bấm "✅ Đã nhập Nhanh": đối chiếu số kho kiểm, khớp thì tick 03 + gỡ nút.
KHÔNG nhập hàng lỗi / phần thiếu (đã trừ ở SL). Dừng, báo kho, KHÔNG Lưu khi: thiếu NCC / NCC không khớp đúng 1 nhà cung cấp
trên Nhanh · SKU không có trên Nhanh / là combo · kho báo không phải Q2 · bất kỳ bước nào không chắc.
Tắt (bot chỉ điền form + chụp, không Lưu): chủ shop gõ "/nhaphang tat"; bật lại "/nhaphang bat". File logs/nhap_hang_tat.

  python3 tools/nhap_hang.py chay HVxxxx     # (bot tự gọi sau /hangve) tạo phiếu nhập cho đợt hàng về
  python3 tools/nhap_hang.py xem
"""
import json, os, re, sys, unicodedata
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orbit_tg as TG  # noqa: E402
import ticket as TK  # noqa: E402
import nhanh as NH  # noqa: E402
import khung as KH  # noqa: E402

ROOT = TK.ROOT
STATE_F = os.path.join(ROOT, "logs", "nhap_hang.json")
TAT_F = os.path.join(ROOT, "logs", "nhap_hang_tat")
ANH_D = os.path.join(ROOT, "logs", "nhap_hang")
URL = "https://nhanh.vn/inventory/bill/import2"
KHO_TEN = "KHO TỔNG - CN QUẬN 2"
esc, tsend, tedit, ten = TK.esc, TK.tsend, TK.tedit, TK.ten


def now():
    return datetime.now()


def bat():
    return not os.path.exists(TAT_F)


def st_doc():
    try:
        return json.load(open(STATE_F, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def st_ghi(st):
    os.makedirs(os.path.dirname(STATE_F), exist_ok=True)
    json.dump(st, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def bo_dau(t):
    t = unicodedata.normalize("NFD", str(t or "").replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def khop_ncc(ncc, ds):
    """Tên NCC kho gõ → đúng 1 tên trong danh sách nhà cung cấp Nhanh ("Xưởng Jeans TRỊNH (0866…)"). Bỏ dấu, không phân biệt
    hoa thường; mọi chữ kho gõ phải có trong tên; bỏ "KHO ĐỒ LỖI …" trừ khi kho gõ chữ "lỗi". → (tên | "", lý do)."""
    k = bo_dau(ncc)
    if not k:
        return "", "kho chưa ghi NCC (dòng \"NCC: tên nhà cung cấp\")"
    tu = k.split()
    ung = [x for x in ds if all(t in bo_dau(re.sub(r"\(\d+\)", "", x)).split() or t in bo_dau(x) for t in tu)]
    if "loi" not in tu:
        ung = [x for x in ung if not bo_dau(x).startswith("kho do loi")]
    if len(ung) == 1:
        return ung[0], ""
    if not ung:
        return "", f"NCC \"{ncc}\" không khớp nhà cung cấp nào trên Nhanh"
    return "", f"NCC \"{ncc}\" khớp {len(ung)} nhà cung cấp: " + "; ".join(ung[:4])


def mon(items, chua_nh=()):
    """Dòng /hangve [(mã mẫu, size, [bill, thực, lỗi])] → ([(SKU, SL nhập)], lỗi). SL nhập = thực tế − lỗi."""
    out, loi = {}, []
    for ma, size, nums in items:
        thuc = nums[1] if len(nums) >= 2 else nums[0]
        n = int(thuc - (nums[2] if len(nums) >= 3 else 0))
        if n <= 0:
            continue
        if ma in chua_nh:
            loi.append(f"{ma}: chưa có SKU trên Nhanh (mẫu mới)"); continue
        sku = str(ma).upper() if not size or str(ma).upper().endswith("-" + str(size).upper()) else f"{ma}-{size}".upper()
        if not NH.ton_sku(sku):
            loi.append(f"{sku}: không thấy trên Nhanh"); continue
        if str(sku).startswith("CB-"):
            loi.append(f"{sku}: là combo — nhập từng SP con"); continue
        out[sku] = out.get(sku, 0) + n
    return list(out.items()), loi


# ======================= tạo việc (kho_flow.hangve gọi) =======================
def tao(dot, ncc, kho, items, chua_nh, rids, chat, mid, who):
    """Sau /hangve: ghi việc + chạy nền. → chữ ngắn để kho_flow nối vào tin hàng về."""
    ds, loi = mon(items, chua_nh)
    if not ds and not loi:   # không có gì để nhập (VD toàn hàng lỗi)
        return ""
    if not str(ncc or "").strip():
        loi.append("kho chưa ghi NCC (thêm dòng \"NCC: tên nhà cung cấp\" như trên Nhanh)")
    if kho != "Kho Tổng Q2":
        loi.append(f"kho báo {kho} — bot chỉ nhập {KHO_TEN}")
    v = {"dot": dot, "ncc": ncc, "ds": ds, "loi_truoc": loi, "rids": rids, "chat": str(chat), "mid": mid, "ai": who,
         "luc": now().strftime("%Y-%m-%d %H:%M"), "tt": "chay", "luu_that": bat()}
    st = st_doc()
    # Chặn nhập đôi (07/12/2026: kho gửi lại /hangve y hệt vì thấy bot báo lỗi): cùng NCC + SKU + SL trong ngày đã Lưu/đang chạy.
    trung = next((x for k, x in st.items() if k != dot and ds and x.get("tt") in ("luu", "chay") and x.get("luc", "")[:10] == v["luc"][:10]
                  and sorted(map(tuple, x.get("ds", []))) == sorted(map(tuple, ds))), None)
    if trung:
        v["tt"] = "trung"; st[dot] = v; st_ghi(st)
        return (f"⚠️ Trùng y đợt {trung['dot']} hôm nay" + (f" (phiếu Nhanh {trung['bill']})" if trung.get("bill") else " (bot đang nhập)")
                + " — bot KHÔNG tạo phiếu nữa, kho ĐỪNG nhập tay. Nếu đúng là hàng về thêm đợt mới thì báo quản lý.")
    st[dot] = v; st_ghi(st)
    if loi:
        ket(dot, "", "; ".join(loi), [], {})
        return ""
    CHAY(dot)
    return "🤖 Bot đang tạo phiếu nhập kho trên Nhanh" + ("" if bat() else " (xem trước, chưa Lưu)") + " — xong báo vào đây."


def _chay_nen(dot):
    import subprocess
    py = os.path.join(ROOT, ".venv", "bin", "python")
    subprocess.Popen([py if os.path.exists(py) else sys.executable, os.path.abspath(__file__), "chay", dot], cwd=ROOT,
                     stdout=open(os.path.join(ROOT, "logs", "nhap_hang.out"), "a"), stderr=subprocess.STDOUT, start_new_session=True)


CHAY = _chay_nen   # sân thử thay bằng hàm giả


# ======================= bấm trên Nhanh =======================
class Dung(Exception):
    """Dừng có chủ ý (chưa Lưu)."""


def _cho(page, ms=1200):
    page.wait_for_timeout(ms)


def _chon(page, o, chu):
    """Ô fakeInput của Nhanh → mở danh sách → bấm đúng mục có chữ `chu` (khớp nguyên văn)."""
    o.click(); _cho(page, 800)
    ok = page.evaluate("""(chu) => { const it = [...document.querySelectorAll('.dropOptions .item')].find(x => x.offsetParent
        && x.innerText.trim() === chu); if (it) it.click(); return !!it; }""", chu)
    _cho(page, 700)
    return ok


def lam(page, v, luu, anh):
    page.goto(URL, wait_until="domcontentloaded"); _cho(page, 4000)
    if NH.het_phien(page):
        raise NH.CanDangNhap("Phiên Nhanh.vn hết hạn (Chrome của bot đang ở trang đăng nhập) — chủ shop gõ /dangnhapnhanh")
    fk = page.locator("input.fakeInput:visible")
    if not _chon(page, fk.nth(0), KHO_TEN) or (fk.nth(0).input_value() or "").strip() != KHO_TEN:
        raise Dung(f"chưa chọn được kho {KHO_TEN}")
    if (fk.nth(1).input_value() or "").strip() != "Nhà cung cấp":
        if not _chon(page, fk.nth(1), "Nhà cung cấp"):
            raise Dung("chưa chọn được loại nhập hàng 'Nhà cung cấp'")
    # Nhanh đổi giao diện 12/2026: Escape không đóng danh sách NCC, bấm lại ô thì kẹt 30s → chọn luôn trong danh sách đang mở.
    doc_ds = """() => [...document.querySelectorAll('.dropOptions .item')].filter(x => x.offsetParent)
        .map(x => x.innerText.trim()).filter(x => x && x !== '--')"""
    fk.nth(2).click(); _cho(page, 1200)
    ten_ncc, ly = khop_ncc(v["ncc"], page.evaluate(doc_ds))
    if not ten_ncc and "không khớp" in ly:   # danh sách dài: gõ vào ô tìm của danh sách rồi đọc lại
        page.keyboard.type(str(v["ncc"]).split()[-1], delay=60); _cho(page, 1500)
        ten_ncc, ly = khop_ncc(v["ncc"], page.evaluate(doc_ds))
    if not ten_ncc:
        raise Dung(ly + " → kho gõ lại /hangve với NCC đúng tên trên Nhanh")
    ok = page.evaluate("""(chu) => { const it = [...document.querySelectorAll('.dropOptions .item')].find(x => x.offsetParent
        && x.innerText.trim() === chu); if (it) it.click(); return !!it; }""", ten_ncc)
    _cho(page, 900)
    if not ok or bo_dau(fk.nth(2).input_value()) != bo_dau(ten_ncc):
        raise Dung(f"chưa chọn được nhà cung cấp {ten_ncc}")
    v["ncc_nhanh"] = ten_ncc
    tim = page.locator("input[placeholder='(F3) Tìm sản phẩm']").first
    for sku, n in v["ds"]:
        tim.click(click_count=3); page.keyboard.type(sku, delay=40); page.keyboard.press("Enter"); _cho(page, 2000)
        dong = page.locator("tbody tr:visible").filter(has=page.get_by_text(sku, exact=True))   # textContent dính mã vạch vào SKU → so đúng phần tử
        if dong.count() != 1:
            raise Dung(f"không thêm được đúng 1 dòng {sku}")
        o_sl = [i for i in dong.first.locator("input[type=text]").all() if i.is_visible()]
        if len(o_sl) < 2 or (o_sl[1].input_value() or "").strip() != "1":   # dò 01/12: [giá nhập (Nhanh tự điền), SL=1, chiết khấu]
            raise Dung(f"không thấy ô SL của {sku}")
        if n != 1:
            o_sl[1].click(click_count=3); page.keyboard.type(str(n), delay=60); page.keyboard.press("Tab"); _cho(page, 700)
        if (o_sl[1].input_value() or "").replace(".", "").strip() != str(n):
            raise Dung(f"SL {sku} chưa đúng {n}")
    gc = page.locator("textarea[placeholder='Ghi chú']").first
    gc.fill(f"Nhập hàng ngày {now():%d/%m/%Y} · NCC {ten_ncc} · {v['dot']} (bot, {v.get('ai', '')})"[:250])
    gc.click(); page.keyboard.press("End"); page.keyboard.type(" "); page.keyboard.press("Backspace")
    f = os.path.join(ANH_D, f"{v['dot']}-form.png"); page.screenshot(path=f, full_page=True); anh.append(f)
    if not luu:
        return ""
    page.locator("button.btn-success", has_text="Lưu").first.click()
    for _ in range(20):
        _cho(page, 1000)
        if "import2" not in page.url:
            break
    else:
        raise Dung("bấm Lưu nhưng Nhanh chưa chuyển trang (phiếu CHƯA lưu)")
    m = re.search(r"[?&]id=(\d+)", page.url)
    f = os.path.join(ANH_D, f"{v['dot']}-xong.png"); page.screenshot(path=f); anh.append(f)
    return m.group(1) if m else "?"


def lam_that(v):
    """Mở Chrome ẩn (hồ sơ nhanh.py) → (ID phiếu | "", lỗi, ảnh)."""
    import fcntl
    from playwright.sync_api import sync_playwright
    os.makedirs(ANH_D, exist_ok=True)
    anh, bill, loi = [], "", ""
    lockf = open(os.path.join(NH.CACHE, ".lock"), "w")
    fcntl.flock(lockf, fcntl.LOCK_EX)
    pw = sync_playwright().start()
    ctx = page = None
    try:
        ctx = NH._ctx(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_viewport_size({"width": 1500, "height": 1000})
        bill = lam(page, v, v.get("luu_that"), anh)
    except Dung as e:
        loi = str(e)
    except Exception as e:
        loi = f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        if loi and page is not None:
            try:
                f = os.path.join(ANH_D, f"{v['dot']}-loi.png"); page.screenshot(path=f, full_page=True); anh.append(f)
            except Exception:
                pass
        for f in (lambda: ctx and ctx.close(), lambda: pw.stop()):
            try:
                f()
            except Exception:
                pass
        fcntl.flock(lockf, fcntl.LOCK_UN); lockf.close()
    return bill, loi, anh


LAM = lam_that   # sân thử thay bằng hàm giả


def chay(dot):
    st = st_doc()
    v = st.get(dot)
    if not v:
        return print("không có việc", dot)
    bill, loi, anh = LAM(v)
    ket(dot, bill, loi, anh, v)


def ket(dot, bill, loi, anh, v0):
    st = st_doc()
    v = st[dot]
    v.update({k: v0[k] for k in ("ncc_nhanh",) if k in v0})
    v.update(bill=bill, loi=loi, xong=now().strftime("%Y-%m-%d %H:%M"))
    mon_ = ", ".join(f"{s}×{n}" for s, n in v["ds"])
    if loi:
        v["tt"] = "loi"
        t = KH.the("Bot chưa tạo phiếu nhập kho Nhanh", f"hàng về {dot}", loi,
                   ["Phiếu CHƯA lưu trên Nhanh", "Kho nhập tay: Xuất nhập kho › Thêm mới › Nhập kho (KHO TỔNG Q2, NCC, SL thực tế − lỗi)",
                    "Xong bấm '✅ Đã nhập Nhanh (gõ ID phiếu)' ở tin hàng về"], "Kho", icon="⚠️", them=[f"📦 {esc(mon_)}"])
    elif not bill:
        v["tt"] = "xem"
        t = KH.the("Đã điền phiếu nhập kho — XEM TRƯỚC", f"hàng về {dot}", "Bot đã điền form như ảnh, CHƯA bấm Lưu (đang tắt)",
                   ["Kho tự nhập y như ảnh rồi bấm '✅ Đã nhập Nhanh (gõ ID phiếu)'", "Chủ shop gõ /nhaphang bat để bot Lưu thật"],
                   "Kho", icon="🔎", them=[f"📦 {esc(mon_)}"])
    else:
        v["tt"] = "luu"
        # chủ shop 01/12/2026: tạo phiếu xong PHẢI nhập số phiếu vào tin hàng về (như kho bấm "✅ Đã nhập Nhanh" + gõ ID):
        # đối chiếu phiếu với số kho kiểm → khớp thì tick 03 + gỡ nút; lệch thì ghi "(⚠️ chưa khớp Nhanh)", giữ nút.
        kq = ""
        try:
            import kho_flow as KF
            kq = KF.kiem_id_phieu(v.get("rids") or [], bill)
        except Exception as e:
            print("nhap_hang: đối chiếu phiếu lỗi", e, flush=True)
        v["sai"] = sai = kq.startswith("\n⚠️")
        for rid in v.get("rids") or []:
            try:
                TG.kho("update", table=TG.sname("03 · NHẬP KHO"), id=rid,
                       fields={"ID phiếu nhập Nhanh": f"{bill} (bot · ⚠️ chưa khớp Nhanh)"} if sai
                       else {"Đã nhập Nhanh.vn": "✓", "ID phiếu nhập Nhanh": f"{bill} (bot)"})
            except Exception as e:
                print("nhap_hang: ghi 03 lỗi", e, flush=True)
        if not sai and v.get("mid"):
            try:   # nút "✅ Đã nhập Nhanh (gõ ID phiếu)" ở tin hàng về không cần nữa
                TG.api("editMessageReplyMarkup", {"chat_id": v["chat"], "message_id": v["mid"], "reply_markup": {"inline_keyboard": []}})
            except Exception as e:
                print("nhap_hang: gỡ nút lỗi", e, flush=True)
        t = KH.the("Bot đã tạo phiếu nhập kho Nhanh", f"phiếu {bill} · hàng về {dot}",
                   f"Nhập {sum(n for _, n in v['ds'])} cái vào {KHO_TEN} · NCC {v.get('ncc_nhanh') or v['ncc']}",
                   [f"✅ Đã ghi phiếu nhập Nhanh {bill} vào bảng 03" + ("" if sai else " + tick 'Đã nhập Nhanh'")]
                   + (["Sửa phiếu trên Nhanh theo số thực tế; bot tự đối chiếu lại (30 phút/lần)"] if sai else []),
                   "Bot", icon="⚠️" if sai else "✅", them=[f"📦 {esc(mon_)}"]) + kq
    st_ghi(st)
    try:
        tsend(v["chat"], t, reply_to=v.get("mid") or None)
        for f in anh[-2:]:
            TG.reply_photo(TG.mk(v["chat"], v.get("mid") or 0), f, f"{dot} · {os.path.basename(f)}")
    except Exception as e:
        print("nhap_hang: gửi kết quả lỗi", e, flush=True)


def cmd(m, arg):
    chat, mid, who = m["chat"]["id"], m["message_id"], ten(m.get("from"))
    a = arg.split()
    if a and a[0].lower() in ("bat", "tat"):
        if str((m.get("from") or {}).get("id")) not in {str(x) for x in TK.duyet_ids()}:
            return tsend(chat, "Chỉ chủ shop bật / tắt được bot tạo phiếu nhập kho.", reply_to=mid)
        if a[0].lower() == "tat":
            os.makedirs(os.path.dirname(TAT_F), exist_ok=True)
            open(TAT_F, "w").write(f"{who} {now():%Y-%m-%d %H:%M}\n")
            return tsend(chat, "🔎 Đã TẮT: hàng về bot chỉ điền phiếu nhập + chụp màn hình, không Lưu.", reply_to=mid)
        if os.path.exists(TAT_F):
            os.remove(TAT_F)
        return tsend(chat, "💾 Đã BẬT: hàng về (/hangve) → bot tự tạo + Lưu phiếu nhập kho trên Nhanh.", reply_to=mid)
    st = st_doc()
    gan = sorted(st.values(), key=lambda x: x.get("luc", ""))[-8:]
    return tsend(chat, f"📥 <b>Bot nhập kho hàng về</b> — {'💾 đang BẬT (tự Lưu)' if bat() else '🔎 đang TẮT (xem trước)'}\n"
                       + "\n".join(f"• {esc(v['dot'])} {esc(v.get('luc', ''))} · {esc(v.get('tt'))}"
                                   + (f" · phiếu {esc(v['bill'])}" if v.get("bill") else "") for v in gan), reply_to=mid)


TK.EXT_CMDS["/nhaphang"] = cmd
TK.EXT_NHOM["/nhaphang"] = ("CHAT_ID",)

if __name__ == "__main__":
    import lark as Lk
    a = sys.argv[1:] or ["help"]
    if a[0] == "chay" and len(a) > 1:
        TK.init(Lk.load_env(), start_worker=False)
        TG.S["env"] = TG.S.get("env") or Lk.load_env()
        chay(a[1])
    elif a[0] == "xem":
        for v in st_doc().values():
            print(v["dot"], v.get("ncc"), v.get("tt"), v.get("bill", ""), v.get("loi", ""))
    else:
        print(__doc__)
