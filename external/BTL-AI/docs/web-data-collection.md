# Trang thu ảnh/video có hướng dẫn

**Bản hiện tại v2:** kiểm tra chất lượng trực tiếp, gửi có đồng ý vào kho web
riêng và đồng bộ về laptop. Xem [hướng dẫn hiện tại](collection-cloud.md).
Nội dung bên dưới mô tả bản v1 ban đầu, chỉ tải ZIP cục bộ.

Ngày bàn giao: 09/12/2026. Phiên bản dữ liệu: `collection_web_v1`.

**Mở trang:** https://face-collection-huan-20261209.genialseahorse2.chatgpt.site

Ai có đường dẫn cũng mở được theo lựa chọn của người dùng. Trang phục vụ mã
HTML/CSS/JS; ảnh/video chỉ ở trong bộ nhớ trình duyệt và tải xuống thiết bị.
Không có API upload, analytics, CDN hoặc lưu khuôn mặt trong localStorage.
Không ghi âm, không tự đăng ký người quay vào gallery.

## Người quay thực hiện

1. Mở link trong Chrome/Safari trực tiếp, tránh trình duyệt bên trong chat.
2. Chọn đúng tên, bắt đầu với **E01 · Đăng ký lần 1**; ghi tên thiết bị, ánh
   sáng và bối cảnh thực tế. Tự xác nhận tên và đồng ý sử dụng dữ liệu cho bài tập.
3. Bấm **Mở camera**, cấp quyền camera. Không cần quyền microphone.
4. Để cả đầu và vai trong hình, cách khoảng 60–80 cm, máy ngang mắt. Tắt filter,
   làm đẹp; tránh ngược sáng, kính phản chiếu. Chỉ một người trong hình.
5. Bấm **Quay theo hướng dẫn**: nhìn thẳng, trái nhẹ, trở giữa, phải nhẹ, hơi
   nâng/hạ cằm, biểu cảm tự nhiên. E01/E02 dài 45 giây; V/T dài 25 giây.
6. Bấm **Chụp ảnh gốc** để lấy thêm ảnh, thay tư thế giữa các ảnh. Xem lại
   từng file và tích ô giữ file đúng người, rõ mặt.
7. Bấm **Tải gói ZIP**, kiểm tra Downloads, gửi ZIP qua kênh riêng của nhóm
   dưới dạng tệp. Camera tắt sau khi yêu cầu tải. Không gửi kiểu video chat nén.
8. **Xóa các file khỏi phiên và bắt đầu lại** khi muốn phiên mới. Nút này xóa
   bản trong trang, không xóa ZIP đã tải trên thiết bị.

Lật gương chỉ ảnh hưởng xem trước; file xuất giữ nguyên chiều camera, không
chèn chữ hay cắt sát mặt. Khung bầu dục là hướng dẫn bố cục, chưa phải detector.
Chuyển tab/ứng dụng, khóa màn hình, dừng sớm, ngắt camera hoặc lỗi recorder tạo
bản dở để xem lại, không xuất như clip hoàn chỉnh. Hãy quay lại đủ một lượt.
Đóng/reload trang làm mất file chưa tải; kiểm tra Downloads trước khi đóng.

E01/E02: mỗi phiên 1–2 clip; V01/V02 và T01/T02: mỗi phiên 2–3 clip + 2–3 ảnh.
Thu các phiên vào thời điểm/bối cảnh thực sự khác nhau. Để bộ test đến sau khi
chốt cấu hình; không quay liền sáu phiên rồi coi là dữ liệu độc lập.
[Protocol đầy đủ](remote-data-collection.md).

## Xác minh và nhập dữ liệu

ZIP gồm `<person>/<split>/<session_code>_<UTC>_<nonce>/`, ảnh JPEG, video
MP4/WebM theo browser, `session.json`, `manifest.unverified.json` và hướng dẫn.
Metadata có phiên bản, thời gian, thiết bị/cấu hình camera báo lại, thời lượng,
MIME, SHA-256, xác nhận đã xem của người quay.

`identity_confirmed=false`, `review_status=PENDING_GROUP_REVIEW`, manifest là
`UNVERIFIED`. Tự chọn tên không phải xác minh danh tính. Nhãn nguồn là
`ORIGINAL_IMAGE`/`ORIGINAL_VIDEO`, không tự coi là `LIVE` hay đã vượt PAD.
Không tự gán lại gallery `member_001` cũ.

Giải nén **mỗi ZIP vào thư mục riêng** dưới `data/raw/web_collection_v1/` để
không ghi đè các manifest. Nhóm kiểm tra đúng người, đồng ý, phiên và chất
lượng trước khi đặt `identity_confirmed=true` trong session.json đã review.

```bash
.venv/bin/python -m tools.collection_kit manifest \
  --root data/raw/web_collection_v1 \
  --output data/processed/web_collection_reviewed_v1.json
```

Lệnh không ghi đè manifest cũ; lần sau dùng tên phiên bản mới. Không đổi split
để tái dùng test vào enrollment. Pipeline hiện có tiếp tục kiểm quality/trích
template, không chạy trong browser. PAD cần phép trình diện thật bằng camera
đánh giá; nguồn video gốc không thay thế phép thử replay/ảnh in/ảnh điện thoại.

## Chạy tại laptop và kiểm thử

```bash
bash scripts/collect_web.sh
# Mở http://localhost:8765 trên chính laptop. Ctrl+C để dừng.
```

Script chỉ phục vụ mã trang trên loopback, không phục vụ dữ liệu riêng của
repo. Máy khác dùng link HTTPS; HTTP qua IP LAN thường không mở được camera.

```bash
node web/face-collection/test.mjs /tmp/collection-web-test.zip
bash scripts/collect_web.sh
# Terminal khác, Node >=22 và Google Chrome:
node tests/collection_web_smoke.mjs
.venv/bin/python -m unittest tests.unit.test_member_files -v
```

Máy hiện tại không có `node` trên PATH, dùng Node của Electron:
`ELECTRON_RUN_AS_NODE=1 /opt/antigravity/antigravity <script.mjs>`.

Kết quả: **621/621 Python regression qua**, 0 lỗi; log tại
`docs/evidence/collection-web-python-tests.txt`. Core JS qua các kiểm tra
ID/split, thời lượng/tư thế, MIME, review/clip dở, manifest UNVERIFIED, CRC32,
ZIP Unicode và đường dẫn trùng/không hợp lệ. Chromium camera giả lập qua consent,
camera không audio, chụp, dừng sớm, quay 25 giây, review, tải ZIP, camera tắt sau
export, không có request HTTP gửi dữ liệu, không tràn ngang ở 390 px.

ZIP xuất thực tế được Python kiểm CRC/manifest, giữ đúng hai asset (ảnh + clip
đầy đủ), bỏ clip dở. OpenCV giải mã WebM 1920×1080 thành công; importer vẫn yêu
cầu nhóm xác minh trước khi tạo nhãn VERIFIED.

Chưa thử điện thoại vật lý hay bốn người thật; chưa đo độ nét/ánh sáng/PAD.
Thông số xin 1080p/30 fps chỉ là ưu tiên, có lưu thông số camera thực tế báo lại.
Không dùng trang thu nguồn để công bố accuracy. Không đổi checkpoint, threshold,
preprocessing hoặc cơ chế từ chối PAD. Chỉ bổ sung `.webm` vào định dạng importer.
