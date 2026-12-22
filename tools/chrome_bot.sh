#!/bin/bash
# Mở Chrome THƯỜNG (không cờ tự động) trên hồ sơ riêng của bot, có cổng điều khiển nội bộ 9333.
# Chủ shop đăng nhập Nhanh + Shopee/TikTok Seller Center trong cửa sổ này (qua được "xác minh con người"), KHÔNG đóng cửa sổ.
# Bot (nhanh.py _ctx) tự nối vào đây; không chạy thì bot rơi về Chrome Playwright cũ.
pkill -f "orbit-runtime/nhanh-chrome" 2>/dev/null; sleep 2
open -na "$HOME/orbit-runtime/kho-chrome/Chrome Kho.app" --args --user-data-dir="$HOME/orbit-runtime/nhanh-chrome" --remote-debugging-port=9333 --no-first-run "${1:-https://nhanh.vn/signin}"
