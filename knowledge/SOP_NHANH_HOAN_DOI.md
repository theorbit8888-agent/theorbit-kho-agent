# SOP Nhanh.vn — nhập hoàn kho hàng sàn + đơn đổi hàng

Soạn từ video hướng dẫn của chủ shop (quay màn hình 27/11/2026, ~10 phút). Video có lời nói nhưng chưa chép được thành chữ,
nên phần dưới chỉ ghi những gì **thấy trên màn hình**. Chỗ đánh dấu ❓ là chỗ cần chủ shop xác nhận.

Bot **chỉ đọc** Nhanh: mọi thao tác dưới đây do kho làm tay. Bot đối chiếu sau mỗi lần đồng bộ Nhanh (`tools/nhap_hoan.py`).

---

## A. Nhập hoàn kho — hàng sàn trả về (Shopee / TikTok)
Dùng cho: khách trả hàng hoàn tiền, giao thất bại / đơn bom (hoàn ĐVVC).

**Bắt đầu từ bảng `SP 09 · HÀNG HOÀN NHẬN`**: kiện kho đã quét `/hoan`, cột trạng thái **MỚI** = chưa nhập Nhanh.

1. Nhanh › **Kênh bán › Sàn TMĐT › Trả hàng hoàn tiền** → chọn tab sàn (**Shopee** / **Tiktok**).
2. Bấm **Nhập hoàn kho**.
3. Chọn **biên bản bàn giao** ở ô bên phải (VD `3869 - 27/11 - KHO TỔNG - CN QUẬN 2 - SPX Express`).
   Chưa có biên bản hôm nay → bấm **+** → *Thêm biên bản bàn giao*:
   - Kho hàng: **KHO TỔNG - CN QUẬN 2**
   - Hãng vận chuyển: theo kiện (**SPX Express** cho Shopee, **J&T Express** cho TikTok…)
     ⚠ Nhanh chỉ nhận đơn vào biên bản **cùng hãng với đơn** (sai hãng báo "Đơn hàng thuộc hãng vận chuyển khác"). Đơn Shopee đi
       **Giaohangnhanh / Việt Nam Post**… → tạo thêm biên bản hãng đó (01/12/2026: 3890 SPX, 3891 GHN, 3892 VNPost). Bot 13h tự làm.
   - Loại biên bản: **Nhận HVC hoàn về**
   - Biên bản sàn: **Biên bản Shopee** / TikTok
   - Ghi chú (nếu có) → **Lưu**
4. Ô quét: để **"ID yêu cầu trả hàng / Mã vận đơn trả"** rồi quét/gõ tem hoàn.
   - Đơn **giao thất bại / đang hoàn** (VD tem `GYECH…` của Giao Hàng Nhanh): đổi ô chọn sang **"Mã vận đơn gốc"** rồi quét.
5. Kiểm dòng sản phẩm hiện ra: **SL xuất**, **SL khách nhận**, **SL mất** → **SL hoàn = SL xuất − SL khách nhận − SL mất**.
   - Khách đã nhận một phần / mất hàng → sửa SL khách nhận / SL mất.
   - Khách đòi hoàn tiền mà không trả hàng → điền SL mất + trạng thái **"Không được đền bù"** (theo hướng dẫn bên phải màn hình Nhanh).
6. Bấm **Xác nhận** → góc phải báo *"Đơn hàng … cập nhật hoàn kho thành công"*; bảng **Đơn hàng đã xác nhận hoàn**
   có dòng mới *Đơn hoàn một phần · Đã hoàn*.
7. Về bảng 09: đổi cột trạng thái dòng đó **MỚI → HOÀN THÀNH**.
   👉 Từ 28/11 bot tự ghi cột **"Nhập hoàn Nhanh" ✅** sau lần đồng bộ kế tiếp (không cần đổi tay nữa).
   ⚠ Trừ **kiện thứ 2 trở đi của cùng một đơn sàn**: dấu ✅ có thể sai (tồn chưa cộng) — xem "Đơn NHIỀU MÓN, khách trả làm NHIỀU KIỆN" bên dưới.

### 🤖 13h bot tự nhập hoàn kho (chủ shop chốt 30/11/2026 — `tools/hoan_tu_dong.py`)
- Mỗi ngày **13h**: **MỌI kiện kho đã báo tới lúc đó** ở bảng 09 (cả kiện quét sáng cùng ngày, cả kiện còn sót hôm trước — chủ shop
  02/12/2026: "cứ 13 giờ phải làm đơn hoàn, đừng kiểu 13 giờ hôm sau mới làm đơn của hôm trước"), **✅ Nguyên vẹn**, Nhanh chưa nhập
  → bot làm y kho làm tay (chạy tay `chay --send YYYY-MM-DD` = chỉ ngày đó):
  biên bản hôm nay (TikTok **JT Express** / Shopee **SPX Express**, "Nhận HVC hoàn về", ghi chú "NHẬP HÀNG HOÀN NGÀY dd/mm (bot)";
  có rồi thì dùng lại) → ô quét chọn **"ID đơn hàng trên sàn TMĐT"** → mã đơn sàn → **SL khách nhận = SL xuất − SL kiện về**
  (Nhanh hay tự điền SL khách nhận = SL xuất sau khi quét → SL hoàn 0, nên bot luôn tự điền) → kiểm **SL hoàn** từng dòng
  = món trong kiện → **Xác nhận** → ghi cột "Nhập hoàn Nhanh" ✅ + báo nhóm Kho.
- Thử thật 30/11/2026 (làm tay đúng các bước bot): dòng 316 (tem 854173248303, TikTok 587321582214612385, SO-B1-RAW-XL×1)
  → biên bản **3884** "30/11 - KHO TỔNG - CN QUẬN 2 - JT Express" (Nhận HVC hoàn về, Biên bản Tiktok) → đơn hoàn **895201861**
  "Đơn hoàn một phần · Đã hoàn"; tồn SO-B1-RAW-XL **56 → 57**. Xác nhận xong khung quét vẫn giữ dòng cũ → bot tải lại trang mỗi đơn.
- Kiện **LỖI** (✅→⚠️ Không nguyên vẹn, chủ shop chốt 01/12/2026): **nhập hoàn như bình thường**, rồi **Kho hàng › Xuất nhập kho ›
  Thêm mới › Xuất kho** (`inventory/bill/export2`): Kho TỔNG Q2, **Loại xuất hàng = "Khác"**, gõ SKU + Enter (thêm dòng, SL 1 → sửa SL),
  **Ghi chú = mã vận đơn kiện lỗi** (VD "854173451565 - hàng hoàn LỖI · đơn … · bot 13h") → **Lưu**. Ghi sổ 11 + sổ tru_ton (không trừ 2 lần).
  Nhập được mà xuất khác lỗi → báo "⚠️ ĐÃ nhập hoàn nhưng CHƯA xuất khác" để kho xuất tay.
- Thử thật 01/12/2026 (làm tay đúng các bước bot) dòng **318** (tem 854173451565, TikTok 587296280028219195, TENEBRA-L, khách đã giặt):
  biên bản **3889** 01/12 JT → đơn hoàn **895578767** (tồn 78 → 79) → **Hóa đơn Xuất Khác #184617** ghi chú
  "854173451565 - hàng hoàn LỖI…" (tồn 79 → 78). tru_ton.py bỏ qua dòng có TRẠNG THÁI / đã "xuất khác" (không trừ lần 2).
- Kiện **thiếu**: **để nguyên, không nhập** — chỉ liệt kê trong tin báo.
- Kiện **BỊ TRÁO** (chủ shop chốt 30/11 sau video): bot nhập **SL mất** (không cộng tồn) + đền bù **"Chưa khiếu nại"** → đơn **…L** → **Thành công**;
  khiếu nại sàn **bot tự gửi** khi kho trả lời ảnh + video (chốt 02/12 — mục "Kiện TRÁO: bot tự khiếu nại sàn" bên dưới).
- Làm xong (nguyên vẹn hay tráo) bot ghi cột **TRẠNG THÁI = HOÀN THÀNH**.
- Kiện đổi hàng (tem "-001"): tạo đơn về (mục B) nếu đơn gốc chỉ 1 món; nhiều món → kho chọn bằng `/dondoi_ve`.
- Không chắc (kho ghi "THỰC NHẬN"/sửa món, món không có trong đơn, tên trên Nhanh không khớp, SL hoàn lệch) → **không Xác nhận**,
  báo "⚠️ Kho làm tay". Tắt: `knowledge/canh_bao.json` → `"nhap_hoan_tu_dong": false`.

### Đơn NHIỀU MÓN, khách trả làm NHIỀU KIỆN (chủ shop bảo ghi 07/12/2026 — hiện LÀM TAY, bot chưa tự làm)
- **Case**: đơn TikTok 587462705560192060 có EDGE-TRANG **S×1 + L×1**. Kiện L về 05/12 (tem 854174192675) → bot nhập, đơn trả
  `…R` **898214302** (biên bản 3924) + phiếu nhập chỉ có L. Kiện S về 06/12 (tem 854174563151, bảng 09 dòng 468) → bot ghi
  "Nhập hoàn Nhanh ✅" nhưng **tồn S KHÔNG cộng** (68, đúng phải 69).
- **Vì sao bot ghi ✅ sai**: `da_nhap` trong `tools/nhap_hoan.py` thấy đơn sàn đã có đơn `…R` là coi như kiện đã nhập, không so
  món của kiện với món trong đơn R. Chưa sửa code → case này phải soát tay.
- **Nhận diện**: bảng 09 có **≥ 2 kiện cùng một mã đơn sàn**. Đừng tin cột ✅ của kiện sau — mở phiếu nhập của đơn R trên Nhanh
  xem đã đủ món của MỌI kiện đã về chưa, và xem tồn từng SKU.
- **Cách nhập món còn thiếu** (đúng thứ tự):
  1. Trang **Nhập hoàn kho** (mục A) → chọn **ĐÚNG biên bản cũ của đơn R** (xem ở ô "Biên bản hoàn" trong đơn R). Chọn biên bản
     khác Nhanh báo *"Đơn hàng hoàn 1 phần đã được thêm vào biên bản khác"*.
  2. Quét tem → để **SL hoàn đủ TẤT CẢ món đã về, kể cả món của kiện trước** → **Xác nhận**. Xác nhận **thay cả danh sách món**
     của đơn R bằng những gì đang có trên form: chỉ để món mới là đơn R mất món cũ.
  3. Lúc này **phiếu nhập vẫn chưa đổi, tồn chưa cộng**. Mở đơn R › **Thao tác › Đổi trạng thái**: **Đã hoàn → Đang hoàn** (lý do
     "Lý do khác") → rồi đổi lại **Đang hoàn → Đã hoàn**. Nhanh gỡ phiếu nhập cũ và tạo phiếu mới đủ món.
  4. Kiểm tồn: món mới **+1**, món của kiện trước **không đổi**. Ghi bảng 09: cột "Nhập hoàn Nhanh" trước, rồi TRẠNG THÁI = HOÀN THÀNH.
- **Không dùng được**: nút **"Hủy xác nhận"** ở trang nhập hoàn (chỉ xoá khung quét, không gỡ đơn trả đã nhập); **Sửa phiếu** nhập
  (Nhanh báo "Màn hình này chỉ hỗ trợ sửa phiếu nhà cung cấp"). **Không xoá đơn R.**
- Làm thật 07/12/2026: phiếu cũ **185442** (L×1) gỡ → phiếu mới **185855** (S×1 + L×1); tồn S 68 → 69, L giữ 139. Phiếu mới mang
  **ngày hôm làm** (07/12), nên báo cáo xuất nhập theo ngày thấy món của kiện trước nhập vào hôm đó thay vì 05/12.

**Kiện lỗi / bị tráo / thiếu** — quy định hiện hành (thay cho chốt 28/11/2026 "không nhập hoàn kho trên Nhanh", sửa 07/12/2026):
- **Lỗi** (Không nguyên vẹn): **nhập hoàn như bình thường rồi xuất khác** món lỗi (chốt 01/12).
- **Bị tráo**: nhập **SL mất** (không cộng tồn), đơn **…L** → **Thành công** (chốt 30/11); khiếu nại sàn bot tự gửi (chốt 02/12).
- **Thiếu**: vẫn **để nguyên, không nhập**. Bot **tag thẳng nhân viên kho Tùng, Lợi** xử lý (chủ shop chốt 07/12/2026: "ping tag trực
  tiếp nhân viên kho") — khiếu nại trên sàn kèm video mở kiện + video đóng gói, xong bấm **⚠️ Đã khiếu nại trên sàn** trên thẻ HHV.
  Tên người được tag: `knowledge/canh_bao.json` → `"kien_thieu_tag"` (id Telegram lấy ở ca.json; `[]` = tắt). Tráo / lỗi không tag.
- Bot 10h / 14h / 18h chỉ nhắc nhập kiện **nguyên vẹn**, không nhắc 3 loại này.

### Kiện BỊ TRÁO trên Nhanh (video chủ shop 30/11/2026 16:41, ~2,5 phút, có lời — chép bằng nhận giọng nói macOS)
Bảng 09: lọc **Tình trạng = 🔀 Bị tráo hàng**, cột **TRẠNG THÁI = CHỜ XỬ LÝ** (VD dòng 95: VTPVN9054992961, TikTok
587162747233994617, OFFSCRIT-M ×1). Trên Nhanh **không cộng tồn** món này (hàng về không phải hàng shop) mà ghi **mất**:
1. Kênh bán › Sàn TMĐT › Trả hàng hoàn tiền › **Nhập hoàn kho**, tab TikTok/Shopee, chọn biên bản hôm nay (VD 3884 30/11 JT).
2. Quét mã kiện → dòng sản phẩm: **SL khách nhận 0** (để trống), **SL mất = SL xuất** (1) → **SL hoàn 0**.
3. Cột **Trạng thái đền bù** = **"Chưa khiếu nại"** (các lựa chọn: Chưa khiếu nại · Đang khiếu nại · Không được đền bù · Đã đền bù).
4. **Xác nhận** → Nhanh tạo đơn **"<mã đơn sàn>L"** bên TikTok (VD 888991145 "587162747233994617L", trạng thái Thành công).
5. Kênh bán › TikTok › Đơn hàng → tìm đơn …L → tick → Thao tác › **Đổi trạng thái** → **Thành công** = xong phần kho của 1 đơn tráo
   (lời chủ shop: "thao tác trạng thái thành công là hoàn thành 1 đơn tráo hàng").
6. **Khiếu nại trên sàn: CSKH làm** (ticket HHV), không phải kho/bot.
Chủ shop chốt 30/11: **bot tự làm bước 1–5 lúc 13h** cho kiện tráo kho đã báo tới 13h; bước 5 chọn **Thành công**; xong ghi
**TRẠNG THÁI = HOÀN THÀNH**. 6 dòng tráo cũ (17–21/11, CHỜ XỬ LÝ) kho đã làm → bot không đụng.

**Tra thêm khi không chắc đơn** (video): Shopee Seller Center › *Đơn Trả hàng/Hoàn tiền hoặc Đơn hủy* › tìm theo tên người mua
(VD đơn GYECHMT4 đã huỷ tự động, khiếu nại bị từ chối → ghi chú ở cột O bảng 09); TikTok Seller Center › *Quản lý đơn hàng*.

---

## B. Đơn đổi hàng (đổi size sau giao) — nhập hàng khách trả về
Trường hợp mẫu trong video: đơn Shopee gốc `261116EH0UXTJK` (ID Nhanh **886786089**, áo Orlymbit **XL**), shop đã gửi
**đơn đi đổi** `888775492` (nhãn **Đơn đi_Đổi**, J&T, size **L**, ghi chú *"261116EH0UXTJK-Đổi hàng … Sang JS-G3-ORLYMBIT-L
Shopee, đổi size XL→L, phí 25k"*). Khi áo **XL** khách gửi về tới kho:

1. Nhanh › **Đơn hàng › Danh sách đơn hàng** → ô **Mã vận đơn** gõ mã đơn đi / mã đơn sàn để tìm đơn đổi.
2. Nhanh › **Kênh bán › Shopee** (hoặc TikTok) → ô **ID Shopee** gõ mã đơn sàn gốc → **Lọc** → ra đơn gốc (886786089).
3. Ở đơn gốc bấm menu **≡** (góc phải) → tạo đơn trả → Nhanh mở trang **Thêm đơn hàng** (`order/manage/add?…&idReturn=<ID gốc>`):
   - Loại: **Khách trả lại hàng**, ô bên dưới tự điền **ID đơn gốc**.
   - Sản phẩm: món khách **trả về** (VD `JS-G3-ORLYMBIT-XL` × 1), **Chọn kho: KHO TỔNG - CN QUẬN 2**.
   - Nhãn **Đơn về_Đổi**, ghi chú CSKH nếu cần.
   - Phần **Vận chuyển**: **tick ô "Tự vận chuyển"** (chủ shop chốt 28/11/2026 — luôn tick, không chọn hãng).
   - Bấm **(F9) Lưu**.
4. Về **Danh sách đơn hàng**: đơn mới có ghi chú *"<mã sàn> (Trả từ đơn: <ID gốc>)"*, nhãn **Đơn về_Đổi**.
   Tick đơn → **Thao tác › Đổi trạng thái** → **Thành công** (ngày giao thành công = hôm nay) → **Đổi trạng thái**.
   → **Phải chuyển Thành công thì Nhanh mới cộng tồn** món khách trả (chủ shop chốt 28/11/2026); Nhanh tạo phiếu nhập trả
   "Trả từ đơn: <ID gốc>" — bot dựa vào phiếu này để đóng ticket. Lưu xong mà quên đổi trạng thái → tồn chưa cộng, ticket không đóng.
5. Ticket đổi sau giao (DHS) ở nhóm Đổi trả: bước **"Chờ nhập kho QLBH"**.
   👉 Từ 28/11 bot tự tick + đóng ticket khi Nhanh có phiếu nhập trả của đơn gốc. Kho bấm "Đã nhập kho QLBH" mà Nhanh
   chưa có phiếu → bot nhắc nhập trước (có nút "Đã kiểm tay" nếu nhập cách khác).

### 🤖 Bot tự làm mục B (từ 30/11/2026 — `tools/don_ve.py`, bài dạy D010)
- Ticket DHS ở bước **"Chờ nhập kho QLBH"** → nút **🤖 Bot tạo đơn về trên Nhanh**, hoặc gõ
  `/dondoi_ve <mã đơn gốc> <SKU khách trả> [SL]` (nhóm Kho / Đổi trả). Bot kiểm trước rồi gửi thẻ → bấm **✅ Làm**.
- Bot mở Chrome riêng (hồ sơ đăng nhập của `nhanh.py`) làm y video: `order/manage/add2?idReturn=<ID gốc>` (= ≡ › *Tạo phiếu
  trả hàng*) → kiểm Khách trả lại hàng + ID gốc + KHO TỔNG Q2 → bỏ món khách không trả / sửa SL → nhãn **Đơn về_Đổi** →
  ghi chú CSKH (nội bộ) = mã đơn sàn → **Tự vận chuyển** (Nhanh tick sẵn) → chiết khấu **100%** (Trả khách = 0) → ô trạng thái
  cuối trang = **Thành công** (Nhanh ghi trên đầu trang: "đã nhận hàng → Thành công") → "Xem chi tiết" → (F9) Lưu.
  Lưu xong chưa thấy Thành công → dự phòng như video: Danh sách đơn › Thao tác › Đổi trạng thái.
  Bước nào không chắc → dừng, chụp màn hình, **không Lưu**. Ô/nút đã dò + điền thử (không Lưu) trên trang thật 30/11/2026.
- **Công tắc**: mặc định **xem trước** (điền form + chụp ảnh, KHÔNG Lưu — kho tự Lưu). Chủ shop xem ảnh đúng vài lần thì
  gõ `/dondoi_ve bat` (tắt: `/dondoi_ve tat`).
- Bot **không làm**: kiện tráo/lỗi/thiếu · Nhanh chưa thấy đơn gốc · Nhanh đã có phiếu nhập trả / đơn trả · hàng sàn hoàn
  (dùng mục A) · SKU không có trong đơn gốc (ghi món TRẢ VỀ, không phải món đổi sang).
- Đã Lưu mà 15 phút sau Nhanh chưa có phiếu nhập trả → bot báo kho kiểm trạng thái.
- Kho ghi mã **đơn đi đổi** (VD bảng 09 dòng 320: kiện tem `802872208941-001`, "Đơn Nhanh" 892257973 = đơn đi Đen XL) → bot tự lần
  ra **đơn gốc** từ ghi chú nội bộ của đơn đi ("261120RW0M03FC-Doi hang…") = 889151283; SKU ghi thiếu tiền tố ("DENIM-XANH-M")
  → bot tự ra mã đủ (SO-B1-DENIM-XANH-M). Đơn gốc đã có đơn về (Nhanh `idReturn`) → chặn, kể cả khi chưa có phiếu.
- **Xem trên sheet**: bảng 09 cột **"Đơn về Nhanh"** = bot đã tạo đơn về (`<ID đơn về> · bot DV-… · giờ · từ đơn <ID gốc> · SKU×SL`);
  cột **"Nhập hoàn Nhanh" ✅** = Nhanh đã cộng tồn (bot tự ghi sau đồng bộ; dòng ghi đơn đi đổi thì bot kiểm theo đơn gốc).
- Lần Lưu thật đầu tiên (30/11/2026, làm tay theo đúng các bước bot): dòng 320 → đơn về **895172531** Thành công,
  phiếu nhập **184573** "Trả từ đơn: 889151283".

**Đơn đi đổi**: CS tạo trên Nhanh (sản phẩm = SKU **đổi sang**, nhãn **Đơn đi_Đổi**). Khi CS gõ MVĐ đơn đi vào ticket, bot đối
chiếu: đơn đi trên Nhanh không có SKU đổi sang → báo nhóm Đổi trả 1 lần.

---

## Bot làm gì (tools/nhap_hoan.py)
| Lúc | Việc |
|---|---|
| Sau mỗi lần đồng bộ Nhanh | Bảng 09: Nhanh có phiếu nhập trả / đơn trả `R` / "Đã chuyển hoàn" → ghi cột **Nhập hoàn Nhanh ✅** (⚠ kiện thứ 2 của cùng đơn sàn: ✅ có thể sai — mục A "Đơn NHIỀU MÓN…") |
| Sau mỗi lần đồng bộ Nhanh | Ticket "Chờ nhập kho QLBH": Nhanh có phiếu nhập trả của đơn gốc → tự tick + đóng |
| Sau mỗi lần đồng bộ Nhanh | Ticket đổi sau giao có MVĐ đơn đi: đơn đi thiếu SKU đổi sang → báo 1 lần |
| 10h / 14h / 18h | Kiện **nguyên vẹn** đã nhận quá `nhap_hoan_ngay` ngày (canh_bao.json, mặc định 1) mà Nhanh chưa nhập → nhắc nhóm Kho kèm các bước ở mục A |

## Quy định chủ shop đã chốt (28/11/2026)
1. ~~Kiện **bị tráo / lỗi**: **không** nhập hoàn kho trên Nhanh.~~ → **đã thay**: lỗi = nhập hoàn + xuất khác (chốt 01/12);
   tráo = nhập SL mất (chốt 30/11); thiếu = vẫn không nhập. Chi tiết ở mục A.
2. Đơn về đổi: luôn **tick "Tự vận chuyển"**, rồi **đổi trạng thái sang Thành công** thì Nhanh mới cộng tồn.

## ❓ Còn cần chủ shop xác nhận
- Cột trạng thái tay ở bảng 09 (MỚI / CHỜ XỬ LÝ / HOÀN THÀNH): giữ song song hay bỏ, dùng cột bot "Nhập hoàn Nhanh"?

### Kiện nguyên vẹn nhưng SAI SẢN PHẨM / SAI SIZE (chủ shop chốt 01/12/2026)
- Món trong kiện không có trong đơn (VD đơn OFFSCRIT-L, kiện về OFFSCRIT-XL — dòng 304, đơn 261127DNCGKJR2) → **bot không nhập hoàn, không tạo đơn về**, để nguyên cho **kho tự xử lý**; bot báo nhóm Kho trong mục "Kho làm tay" (ghi rõ món kiện có / món đơn gồm).
- Khác với kiện kho đã ghi "bị tráo" ở bảng 09 (bot làm SL mất + Chưa khiếu nại) và đơn đổi -001 (bot tạo đơn về đổi).

### Khiếu nại đơn trả CHƯA VỀ KHO (chủ shop chốt 01/12/2026 — tools/khieu_nai.py, lệnh /khieunai)
- **10h mỗi ngày** (chủ shop chốt 01/12) bot đọc trả hàng Shopee (bộ lọc "Hết hạn trong 1 ngày") + TikTok (tab Đang chờ bạn), lấy yêu cầu
  **còn ≤ 1 ngày** mà sàn/ĐVVC báo **hàng trả đã giao cho shop** nhưng **bảng 09 chưa có kiện** (theo MVĐ trả hoặc mã đơn).
- Bot báo nhóm Kho, mỗi kiện 2 nút: **✅ Có hàng** (kho quét /hoan, không khiếu nại) · **❌ Chưa nhận** (bot khiếu nại sàn).
  Kho bấm ngay trong ngày (hạn ghi trên thẻ). Bot KHÔNG tự khiếu nại khi kho chưa bấm (01/12: 3 kiện SPX báo giao 29–30/11,
  bảng 09 chưa có, kho kiểm lại thì CÓ hàng).
- Shopee: nút "Khiếu Nại" → lý do **"Chưa nhận được hàng trả về"** + mô tả (MVĐ trả, ngày ĐVVC báo giao).
- **Không cần hình ảnh** (chủ shop 01/12): Shopee chỉ cần chọn lý do → **Tiếp tục** → **Xác nhận**; TikTok chọn lý do + chi tiết
  → Gửi. Bot chụp khung đơn (mã đơn + hành trình hàng trả "Đã giao") chỉ để gửi vào nhóm Kho cho mọi người xem, không tải lên sàn.
- TikTok: nút "Kháng nghị" → lý do **"Tôi không nhận được kiện hàng hoàn trả"** + "Thêm chi tiết" (≤200 ký tự) → Gửi; tải bằng
  chứng không bắt buộc. TikTok chỉ mở form khi kiện trả đã giao hoặc 5 ngày chưa giao — chưa mở thì bot báo CSKH gửi tay sau.
- Mặc định **xem trước**: bot điền form, chụp gửi nhóm rồi bấm Hủy. Chủ shop gõ **/khieunai bat** để gửi thật, **/khieunai tat** để tắt.
- Chrome của bot phải đăng nhập Shopee + TikTok Seller Center: chủ shop gõ **/dangnhapsan** (1 lần, có OTP thì nhập).

### Kiện TRÁO: bot tự khiếu nại sàn · hàng LỖI không kiện (chủ shop chốt 02/12/2026 — tools/khieu_nai.py + ticket.py)
- "Chỉ kiện những đơn bị tráo hàng thôi, không nguyên vẹn không cần kiện."
- Kho `/hoan` chọn **⚠️ Không nguyên vẹn** → ticket HHV **đóng luôn** ("không khiếu nại — hàng lỗi"); 13h bot nhập hoàn + xuất khác như cũ.
  Ticket lỗi cũ còn "Chờ khiếu nại sàn" → lượt 10h bot đóng.
- Kho `/hoan` chọn **🔀 Bị tráo** → bot hỏi kho trả lời **ẢNH hàng trong kiện + VIDEO mở kiện** (thấy rõ mã vận đơn, ≤ 20MB vì bot
  Telegram chỉ tải được tới 20MB) + ghi chú tráo gì. Đủ → bot tự khiếu nại (công tắc chung `/khieunai bat|tat`):
  - **TikTok**: Kháng nghị → "Khách hàng trả nhầm sản phẩm" → ảnh vào "Bằng chứng về kiện hàng trả và thành phần", video vào
    "Video mở kiện hàng trả" (2 ô BẮT BUỘC) → "Thêm chi tiết" → Gửi. TikTok chỉ mở khi kiện trả "Đã giao"; chưa mở → thử lại 10h.
  - **Shopee**: Khiếu Nại → "Hàng trả về không phải hàng của Shop" + mô tả → Tiếp tục → (có ô bằng chứng thì tải ảnh/video) → Xác nhận.
    Phải làm khi yêu cầu còn "Chờ bạn xác nhận hàng trả về" — quá hạn Shopee hoàn tiền khách, mất nút (HHV20033: kiện về 01/11, kho quét 02/12).
  - Gửi xong ticket sang "Chờ sàn trả lời"; bot lỗi → thẻ báo CSKH gửi tay + nút "⚠️ Đã khiếu nại trên sàn" như cũ.
- **10h mỗi ngày** bot đọc kết quả trên sàn của ticket tráo đang mở → tự đóng: sàn chấp nhận / từ chối / (Shopee) quá hạn;
  thấy đã khiếu nại tay → chuyển "Chờ sàn trả lời". Kiện **thiếu**: từ 07/12/2026 bot tag thẳng kho **Tùng, Lợi** xử lý
  (thay câu cũ "CSKH làm tay") — xem mục A.
- Form dò trên trang thật 02/12/2026 (mở rồi Hủy, không gửi). Các ca CSKH thắng trước đây: Shopee khiếu nại trong 1 ngày
  (HHV20022); TikTok "từ chối kiện hoàn trả / tranh chấp" (HHV20028, 20029) và "Kháng nghị" (HHV20030).

### 13h: các ca trước phải làm tay, nay bot tự làm (chủ shop 02/12/2026: "đảm bảo các quy trình này sẽ được tự động hoá hết")
Rút từ 62 kiện ngày 02/12 + 25 kiện ngày 01/12 làm tay trên Nhanh (đối chiếu từng đơn):
- **Đơn ngoài 14 ngày** (kiện hoàn hay về đơn 20–45 ngày trước): cache bot chỉ 14 ngày → trước báo "Nhanh chưa thấy đơn". Nay 13h
  tra thẳng Nhanh `shopOrderId` / `id` / `carrierCode` (không cần ngày), ghi thêm vào orders.json — `nhanh.bo_sung_don`.
- **Tem không ra đơn** (VTPVN…, spxvn… viết thường): 13h tra trên trang Trả hàng của sàn (CHỈ ĐỌC) → ghi sổ mã hoàn + cột "Đơn Nhanh".
  Sàn cũng không ra (VD SPRVN06788895903B) → kho làm tay.
- **Quà tặng** (COMBO RANDOM BOX…): Nhanh để ở "gifts", dòng quà trong khung quét KHÔNG có ô SL → bot tính quà là món của đơn,
  bỏ qua dòng quà khi điền (Nhanh tự theo món chính).
- **Kho ghi SKU khác chữ màu** (PRERICH-TRANG-L ↔ Nhanh PRERICH-WHITE-L) hoặc thiếu "x1" với đơn 1 cái → bot hiểu cùng món.
  Khác SIZE thật vẫn là sai món → kho tự xử lý.
- **"Tự Vận Chuyển"**: Nhanh nhận vào biên bản JT/SPX → không tạo biên bản riêng.
- **Kiện tráo**: đền bù theo ticket HHV — quá hạn / sàn từ chối → "Không được đền bù", sàn chấp nhận → "Đã đền bù", còn lại "Chưa khiếu nại".
- **Đơn đổi (-001)**: ghi chú đơn đi gõ nhầm mã gốc (5↔S, 0↔O, 1↔I, 8↔B, 2↔Z) → bot thử từng chữ, nhận khi ra ĐÚNG 1 đơn;
  đơn gốc ở KHO CỬA HÀNG PN → đơn về đổi kho sang KHO TỔNG Q2 (kiện về Q2); kiện đổi **Không nguyên vẹn** → tạo đơn về rồi
  **xuất khác** món lỗi (chủ shop chốt 02/12). Tráo / thiếu vẫn không tạo đơn về.
- Kiện kho báo **trước 13h** → làm ngay lượt 13h cùng ngày; báo **sau 13h** → lượt 13h hôm sau (chủ shop chốt 02/12/2026).
