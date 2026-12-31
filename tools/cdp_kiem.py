#!/usr/bin/env python3
"""Kiểm Chrome kho (cổng 9333) TRƯỚC khi nối: 1 tab treo renderer là connect_over_cdp treo theo (sự cố 30–31/12).
Hỏi từng tab qua websocket. Tab treo mà là trang danh sách bot tự mở → đóng. Tab khác treo → KHÔNG đóng, báo tên trang.
  cdp_kiem.py            # kiểm cổng 9333, in kết quả
"""
import json, sys, urllib.request
from urllib.parse import urlsplit
from websockets.sync.client import connect

CHO = 5          # giây chờ mỗi lần hỏi
LAN = 2          # hỏi 2 lần: tab đang tải nặng không bị đóng oan
DUOC_DONG = (("seller-vn.tiktok.com", "/order/return"), ("banhang.shopee.vn", "/portal/sale/returnrefundcancel"))


class TabTreo(RuntimeError):
    pass


def _http(url, method="GET"):
    return urllib.request.urlopen(urllib.request.Request(url, method=method), timeout=6).read()


def _tra_loi(ws_url):
    for _ in range(LAN):
        try:
            with connect(ws_url, open_timeout=CHO, close_timeout=1, max_size=None) as ws:
                ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": "1"}}))
                while json.loads(ws.recv(timeout=CHO)).get("id") != 1:
                    pass
                return True
        except Exception:
            pass
    return False


def _ten(url):
    u = urlsplit(url)
    return (u.netloc + u.path) or url[:60]     # bỏ tham số (không lộ mã đơn/khoá)


def _cua_bot(url):
    u = urlsplit(url)
    return any(u.netloc == h and u.path.rstrip("/") == p for h, p in DUOC_DONG)


def kiem(cdp="http://127.0.0.1:9333"):
    """→ danh sách tab đã đóng. Raise TabTreo nếu còn tab treo không được phép đóng."""
    tabs = [t for t in json.loads(_http(cdp + "/json/list")) if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
    treo = [t for t in tabs if not _tra_loi(t["webSocketDebuggerUrl"])]
    dong = [t for t in treo if _cua_bot(t.get("url", ""))]
    if dong and len(dong) == len(tabs):
        _http(cdp + "/json/new?about:blank", "PUT")   # đóng tab cuối là tắt cửa sổ Chrome → mở tab trống trước
    for t in dong:
        _http(f"{cdp}/json/close/{t['id']}")
        print("cdp_kiem: đã đóng tab treo", _ten(t.get("url", "")), flush=True)
    con = [_ten(t.get("url", "")) for t in treo if t not in dong]
    if con:
        raise TabTreo("Chrome kho có tab treo, bot không tự đóng: " + ", ".join(con) + " — đóng tay tab đó rồi chạy lại")
    return [_ten(t.get("url", "")) for t in dong]


if __name__ == "__main__":
    print("đã đóng:", kiem(*sys.argv[1:2]))
