#!/bin/bash
# Cài listener bot kho chạy nền (launchd), tự bật lại khi máy khởi động hoặc listener chết + cảnh báo kho 9h sáng.
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd -P)"  # đường thật: launchd không được đọc ~/Desktop
PLIST=~/Library/LaunchAgents/vn.theorbit.kho-agent.plist
mkdir -p "$DIR/logs" ~/Library/LaunchAgents
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/tools/listener.py</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$DIR/logs/listener.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/listener.out</string>
</dict></plist>
EOF
# Cảnh báo kho mỗi sáng 9h (chỉ đọc Base + gửi tin, không gọi Claude)
NHAC=~/Library/LaunchAgents/vn.theorbit.kho-agent.nhac.plist
cat > "$NHAC" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.nhac</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>$DIR/tools/lark.py</string><string>nhac</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>9</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>$DIR/logs/nhac.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/nhac.out</string>
</dict></plist>
EOF
# Báo SẾP 9:30: đơn SX đến hạn / quá hạn / sắp về mà chưa thấy hàng về (tools/sep_hang.py, chủ shop 05/12/2026)
SEP=~/Library/LaunchAgents/vn.theorbit.kho-agent.sephang.plist
cat > "$SEP" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.sephang</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>$DIR/tools/sep_hang.py</string><string>nhac</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>9</integer><key>Minute</key><integer>30</integer></dict>
  <key>StandardOutPath</key><string>$DIR/logs/sep_hang.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/sep_hang.out</string>
</dict></plist>
EOF
# Ticket CS 9:05 sáng: quá hạn hoàn, chưa gọi, chờ duyệt, phạt kho; thứ 2 thêm báo cáo tuần (tools/ticket.py)
TK=~/Library/LaunchAgents/vn.theorbit.kho-agent.ticket.plist
cat > "$TK" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.ticket</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>$DIR/tools/ticket.py</string><string>nhac</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>9</integer><key>Minute</key><integer>5</integer></dict>
  <key>StandardOutPath</key><string>$DIR/logs/ticket-nhac.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/ticket-nhac.out</string>
</dict></plist>
EOF
# Việc thủ kho (tools/kho_flow.py hen): 9:02 đầu ngày, 10:15 đơn huỷ sau in trước shipper, 12:00 + 18:00 đối soát shipper (D004), 17:30 danh sách kiểm kho + kiện sàn báo hoàn chưa nhận; 17:00 chốt ca; 18:00 nhắc lại
KF=~/Library/LaunchAgents/vn.theorbit.kho-agent.flow.plist
cat > "$KF" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.flow</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>$DIR/tools/kho_flow.py</string><string>hen</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><array>
    <dict><key>Hour</key><integer>9</integer><key>Minute</key><integer>2</integer></dict>
    <dict><key>Hour</key><integer>10</integer><key>Minute</key><integer>15</integer></dict>
    <dict><key>Hour</key><integer>12</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>17</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>17</integer><key>Minute</key><integer>30</integer></dict>
    <dict><key>Hour</key><integer>18</integer><key>Minute</key><integer>0</integer></dict>
  </array>
  <key>StandardOutPath</key><string>$DIR/logs/flow.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/flow.out</string>
</dict></plist>
EOF
# Đọc Nhanh.vn (đơn TikTok/Shopee/ngoài sàn + tồn) 30 phút/lần, 7h–23h, Chrome ẩn hồ sơ riêng (tools/nhanh.py)
NH=~/Library/LaunchAgents/vn.theorbit.kho-agent.nhanh.plist
cat > "$NH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.nhanh</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/tools/nhanh.py</string><string>sync</string><string>--gio</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>1800</integer>
  <key>StandardOutPath</key><string>$DIR/logs/nhanh-sync.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/nhanh-sync.out</string>
</dict></plist>
EOF
# CS + cửa hàng (tools/cua_hang.py hen): 10/14/18h việc treo, 21:30 sổ CK cho chủ shop, 21:50 nhắc chốt ca, CN 22h báo cáo tuần
CHJ=~/Library/LaunchAgents/vn.theorbit.kho-agent.cuahang.plist
cat > "$CHJ" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.cuahang</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>$DIR/tools/cua_hang.py</string><string>hen</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><array>
    <dict><key>Hour</key><integer>10</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>14</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>18</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>21</integer><key>Minute</key><integer>30</integer></dict>
    <dict><key>Hour</key><integer>21</integer><key>Minute</key><integer>50</integer></dict>
    <dict><key>Hour</key><integer>15</integer><key>Minute</key><integer>50</integer></dict>
    <dict><key>Hour</key><integer>16</integer><key>Minute</key><integer>20</integer></dict>
    <dict><key>Hour</key><integer>22</integer><key>Minute</key><integer>20</integer></dict>
    <dict><key>Weekday</key><integer>0</integer><key>Hour</key><integer>22</integer><key>Minute</key><integer>5</integer></dict>
  </array>
  <key>StandardOutPath</key><string>$DIR/logs/cuahang.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/cuahang.out</string>
</dict></plist>
EOF
# Nhập hoàn kho TỰ ĐỘNG 13h (chủ shop chốt 30/11, 02/12/2026): MỌI kiện kho đã báo tới 13h (cả sáng nay) → Nhanh
H13=~/Library/LaunchAgents/vn.theorbit.kho-agent.hoan13h.plist
cat > "$H13" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.hoan13h</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/tools/hoan_tu_dong.py</string><string>chay</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>13</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>$DIR/logs/hoan13h.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/hoan13h.out</string>
</dict></plist>
EOF
# Khiếu nại đơn trả chưa về kho (chủ shop chốt 01/12/2026): đọc trả hàng Shopee/TikTok còn ≤1 ngày, kiện chưa có ở bảng 09
# → hỏi kho (Có hàng / Chưa nhận). Chạy 1 lần/ngày lúc 10h (chủ shop chốt 01/12). Kho bấm Chưa nhận → bot mở form khiếu nại (khieu_nai.py chay).
KN=~/Library/LaunchAgents/vn.theorbit.kho-agent.khieunai.plist
cat > "$KN" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.khieunai</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/tools/khieu_nai.py</string><string>quet</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>10</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>$DIR/logs/khieu_nai.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/khieu_nai.out</string>
</dict></plist>
EOF
# Đọc NHANH 3 phút/lần (7h–23h, chủ shop 21/11): tồn 2 kho + đơn vừa đổi + báo đơn huỷ sau in. Python thuần, không gọi Claude.
NHN=~/Library/LaunchAgents/vn.theorbit.kho-agent.nhanh3p.plist
cat > "$NHN" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.nhanh3p</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/tools/nhanh.py</string><string>sync</string><string>--nhanh</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartInterval</key><integer>180</integer>
  <key>StandardOutPath</key><string>$DIR/logs/nhanh-3p.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/nhanh-3p.out</string>
</dict></plist>
EOF
# BIÊN BẢN 50k (chủ shop chốt 07/12/2026): soát việc bị bỏ không xử lý — KHO 18:05 (sau đối soát 18h), CS cuối ca 16:00 và 22:00.
# Mặc định XEM TRƯỚC (chỉ nhắn chủ shop); chủ shop gõ /bienban bat thì bot mới tự lập + báo nhóm. Python thuần, không gọi Claude.
BBK=~/Library/LaunchAgents/vn.theorbit.kho-agent.bienban-kho.plist
cat > "$BBK" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.bienban-kho</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/tools/bien_ban.py</string><string>kho</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>18</integer><key>Minute</key><integer>5</integer></dict>
  <key>StandardOutPath</key><string>$DIR/logs/bien_ban.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/bien_ban.out</string>
</dict></plist>
EOF
BBC=~/Library/LaunchAgents/vn.theorbit.kho-agent.bienban-cs.plist
cat > "$BBC" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>vn.theorbit.kho-agent.bienban-cs</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/tools/bien_ban.py</string><string>cs</string><string>--send</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StartCalendarInterval</key><array>
    <dict><key>Hour</key><integer>16</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>22</integer><key>Minute</key><integer>0</integer></dict>
  </array>
  <key>StandardOutPath</key><string>$DIR/logs/bien_ban.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/bien_ban.out</string>
</dict></plist>
EOF
if grep -q "NHANH_ACCESS_TOKEN=." ~/.config/orbit-kho/nhanh_api.env 2>/dev/null; then
  launchctl unload "$NHN" 2>/dev/null || true; launchctl load "$NHN"
fi
# Chủ shop chốt 02/12/2026: bật GỬI THẬT khiếu nại sàn (/khieunai bat) + LƯU THẬT đơn về đổi (/dondoi_ve bat) ngay khi cập nhật,
# không phải gõ lệnh. Chỉ bật 1 LẦN (dấu logs/.bat_mac_dinh_0212): sau đó ai gõ /khieunai tat, /dondoi_ve tat thì vẫn giữ tắt.
if [ ! -f "$DIR/logs/.bat_mac_dinh_0212" ]; then
  echo "chủ shop chốt 02/12/2026 (install_launchd.sh)" > "$DIR/logs/khieu_nai_bat"
  echo "chủ shop chốt 02/12/2026 (install_launchd.sh)" > "$DIR/logs/don_ve_bat"
  touch "$DIR/logs/.bat_mac_dinh_0212"
  echo "Đã bật: bot gửi khiếu nại sàn thật + lưu đơn về đổi thật (tắt: /khieunai tat, /dondoi_ve tat)"
fi
# job đọc Nhanh ($NH) chỉ bật sau khi đăng nhập Nhanh (nhanh.py login tự bật)
for p in "$PLIST" "$NHAC" "$SEP" "$TK" "$KF" "$CHJ" "$H13" "$KN" "$BBK" "$BBC"; do launchctl unload "$p" 2>/dev/null || true; launchctl load "$p"; done
echo "Đã bật listener + cảnh báo 9h + ticket 9:05 + việc kho 9:02/10:15/12:00 đối soát shipper/17:00/17:30 kiểm kho/18:00 + nhập hoàn kho 13h. Log: $DIR/logs/listener.out, nhac.out, ticket-nhac.out, flow.out"
