#!/usr/bin/env python3
"""Đọc yêu cầu trả hàng/hoàn tiền TikTok + Shopee qua Chrome KHO (cổng 9333) rồi giao hoan_san.py báo nhóm.
Thay tác vụ Claude `kho-hoan-tien-san` (tắt 25/11). Chủ shop duyệt bật lại 30/12/2026. launchd: vn.theorbit.kho-agent.hoansan (8h–22h, 2h/lần).
CHỈ ĐỌC sàn: tab riêng, chạy doc_san.js, đóng tab mình mở. Không bấm duyệt/từ chối/khiếu nại. Không mở Chrome thứ 2.
  doc_hoan_san.py          # đọc + xem thử, không gửi
  doc_hoan_san.py --send   # đọc + báo nhóm Đổi trả + nhóm Kho
"""
import json, os, subprocess, sys, time
from playwright.sync_api import sync_playwright
import cdp_kiem
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(R, "logs", "san", "tmp")
CDP = "http://127.0.0.1:9333"
HONG = os.path.join(R, "logs", "san", "hoansan_hong.json")   # số lượt hỏng LIỀN mỗi sàn; CEO canh_gac.py đọc
SAN = {"tiktok": ("https://seller-vn.tiktok.com/order/return?tab=800&sub_tab_pending=sub_tab_pending_all", "__docHoanTikTok"),
       "shopee": ("https://banhang.shopee.vn/portal/sale/returnrefundcancel", "__docHoanShopee")}


def doc(ctx, k):
    url, ham = SAN[k]
    pg = ctx.new_page()
    try:
        pg.set_default_timeout(60000)
        pg.goto(url, wait_until="domcontentloaded")
        time.sleep(8)
        if "login" in pg.url or "signin" in pg.url:
            raise RuntimeError("chưa đăng nhập")
        pg.evaluate("()=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim()==='Đã hiểu');if(b)b.click()}")
        pg.evaluate("s=>{(0,eval)(s);return 1}", open(os.path.join(R, "tools", "doc_san.js"), encoding="utf-8").read())
        # quá 4 phút thì tự bỏ để finally còn đóng tab (đợi tiến trình cha kill là sót tab)
        kq = pg.evaluate(f"async()=>await Promise.race([window.{ham}(), new Promise((_,x)=>setTimeout(()=>x(new Error('đọc quá 4 phút')),240000))])")
        print(k, kq)
        # 0 dòng mà không thấy khung trang = đọc hỏng, KHÔNG được báo "không có yêu cầu nào"
        neo = "Đang chờ bạn" if k == "tiktok" else "Đơn Trả hàng Hoàn tiền"
        if neo not in pg.inner_text("body") or (kq["n"] == 0 and kq["tong"] > 0):
            raise RuntimeError("trang không ra danh sách")
        return pg.evaluate("()=>window.__out") or ""
    finally:
        pg.close()


def mot_san(k):
    """Tiến trình con: đọc 1 sàn, thử 2 lần. Trả 0 nếu ghi được file."""
    f = os.path.join(TMP, f"hoan-{k}.csv")
    with sync_playwright() as p:
        ctx = None
        for lan in (1, 2):
            t = time.time()
            try:
                if ctx is None:      # nối lỗi → lượt 2 kiểm tab treo lại rồi nối lại
                    cdp_kiem.kiem(CDP)
                    ctx = p.chromium.connect_over_cdp(CDP, timeout=60000).contexts[0]
                s = doc(ctx, k)
                open(f, "w", encoding="utf-8").write(s)
                print(k, f"xong {time.time() - t:.0f}s", flush=True)
                return 0
            except Exception as e:
                print(k, "lần", lan, "lỗi:", str(e).splitlines()[0][:150], flush=True)
    return 1


def ghi_hong(ok):
    """ok = {sàn: đọc được?} → đếm lượt hỏng liền; ≥2 là canh gác CEO báo lỗi."""
    try:
        d = json.load(open(HONG))
    except Exception:
        d = {}
    d = {k: 0 if v else d.get(k, 0) + 1 for k, v in ok.items()}
    d["luc"] = time.strftime("%d/%m %H:%M")
    json.dump(d, open(HONG, "w"), ensure_ascii=False)


def main():
    os.makedirs(TMP, exist_ok=True)
    arg, con = [], {}
    for k in SAN:
        f = os.path.join(TMP, f"hoan-{k}.csv")
        if os.path.exists(f):
            os.remove(f)      # không bao giờ báo bằng số của lượt trước
        con[k] = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--san", k])
    kq_san = {}
    for k, c in con.items():
        try:
            ok = c.wait(timeout=600) == 0
        except subprocess.TimeoutExpired:
            c.kill(); ok = False
        kq_san[k] = ok
        if ok:
            arg += [f"--{k}", os.path.join(TMP, f"hoan-{k}.csv")]
    if "--send" in sys.argv:
        ghi_hong(kq_san)
    print(time.strftime("%d/%m %H:%M:%S"), "đọc xong:", arg[::2], flush=True)
    r = subprocess.run([sys.executable, os.path.join(R, "tools", "hoan_san.py"), *arg, *(["--send"] if "--send" in sys.argv else [])], cwd=R).returncode
    print(time.strftime("%d/%m %H:%M:%S"), "báo xong, mã", r, flush=True)
    return r


if __name__ == "__main__":
    sys.exit(mot_san(sys.argv[2]) if sys.argv[1:2] == ["--san"] else main())
