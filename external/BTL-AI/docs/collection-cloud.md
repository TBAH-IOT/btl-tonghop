# Thu dữ liệu trực tiếp: chất lượng, kho riêng và đồng bộ dự án

Phiên bản `collection_web_v2`, ngày 09/12/2026. Người dùng đã đổi lựa chọn từ
lưu laptop sang **cho phép lưu trên web và tải về dự án**. Đây là thay đổi có
đồng ý; các yêu cầu giữ dữ liệu cá nhân ngoài Git vẫn áp dụng.

Trang: https://face-collection-huan-20261209.genialseahorse2.chatgpt.site

## Cách dùng cho từng người

Mở `outputs/collection_cloud/participant-links.txt` trên laptop, gửi riêng đúng
dòng cho đúng người. File này có mã truy cập; không commit hoặc gửi công khai.
Bốn người vẫn dùng ID xuan_huan, anh_hao, van_hoang, nhat_trung. Mã gắn với từng
ID; chọn tên khác mã sẽ không gửi được. Link không tự bật camera hoặc tự đồng ý.

1. Mở link riêng trong Chrome/Safari, chọn phiên E01, ghi thiết bị/bối cảnh.
2. Tích xác nhận đúng người, đồng ý thu hình, và **đồng ý tự gửi file vào kho
   riêng trên web**. Nếu không bật gửi, vẫn có đường tải ZIP cục bộ.
3. Mở camera, chờ model kiểm tra tại thiết bị tải xong. Sửa lỗi hiện trên màn
   hình: không thấy mặt, nhiều mặt, mặt nhỏ/sát mép, thiếu/thừa sáng hoặc mờ.
4. Khi chất lượng ổn định, bấm quay và làm theo chỉ dẫn. Trong lúc quay vẫn có
   phản hồi chất lượng. Clip đủ thời gian nhưng chưa đủ chất lượng phải quay lại.
5. Sau khi quay/chụp xong, file đạt kiểm tra thu hình tự gửi. Chờ **đã lưu**;
   lỗi mạng có nút **Gửi lại**. Đừng đóng tab khi còn đang gửi.
6. Trạng thái **đã tải về dự án** chỉ hiện khi laptop đã tải file và kiểm SHA-256.
   Điều này vẫn chưa có nghĩa là nhóm xác minh danh tính hoặc đã thêm gallery.

E01/E02 dài 45 giây, V/T dài 25 giây. Các phiên phải thực sự khác thời điểm/bối
cảnh. Giữ test riêng đến sau khi chốt cấu hình. Không copy video đổi tên để đủ
phiên; không chia frame cùng nguồn vào nhiều split.

## Kiểm tra chất lượng thực hiện gì

MediaPipe Face Detector chạy cục bộ trong browser, runtime/model cùng nguồn với
trang, không dùng API phân tích mặt bên ngoài. Model BlazeFace chỉ hỗ trợ thu
dữ liệu; YuNet/SFace/MiniFASNetV2 và cấu hình PAD của dự án giữ nguyên.
Nguồn triển khai: [MediaPipe Web](https://developers.google.com/edge/mediapipe/solutions/vision/face_detector?tab=Web).
Runtime `@mediapipe/tasks-vision@0.10.32` và model được ghim hash/giấy phép tại
`web/face-collection/dist/vendor/provenance.json`.

Heuristic phiên bản `collection_quality_v2`: một mặt, cạnh mặt ít nhất 120 px
trong ảnh gốc, confidence >=0.8, cách biên 3%, độ sáng mặt 45–220/255, variance
Laplacian >=40 trên ROI mặt resize160×160. Đây là giới hạn thu hình ban đầu,
chưa hiệu chỉnh bằng bộ validation thiết bị; không phải threshold PAD.

Chờ ba mẫu chất lượng tốt liên tiếp để mở nút quay/chụp; bằng chứng cũ hơn 1s
không được dùng. Video cần >=12 quan sát, >=80% tốt, bao phủ gần đủ thời lượng,
không có khoảng đo cách nhau >1.5s, mẫu cuối tốt và **không có MULTI_FACE**.
Model lỗi/không tải được giữ trạng thái chưa kiểm tra, không tự cho qua.

Kiểm tra không chứng minh danh tính, không xác minh đủ các góc đầu, không đảm
bảo ảnh không bị che một phần, không phát hiện filter, không phải PAD/challenge.
Nhóm vẫn xem lại nguồn trước khi sử dụng. Chưa đo accuracy chất lượng trên bốn
người/điện thoại thật. Số lượng pixel/ánh sáng/blur không bảo chứng train tốt.

## Kho riêng và cập nhật dự án

Sites Worker dùng R2 riêng. Trang và các tệp runtime có thể mở công khai; file
khuôn mặt không có URL công khai. Upload cần mã riêng đúng người và consent;
chỉ quyền quản trị cục bộ mới tải/list toàn bộ dữ liệu. Mã quản trị nằm trong
secret của Sites và file `outputs/collection_cloud/credentials.json` quyền600,
không nằm trong mã browser/repo. Mỗi người có thể xóa bản trên web bằng nút tại
file vừa gửi; bản đã tải về dự án cần nhóm xóa riêng khi có yêu cầu.

Một file được commit sau khi quay/chụp hoàn chỉnh, không phải từng frame video
rời. Giới hạn32 MiB/file, 250 file/người. Ràng buộc đuôi file/loại/phiên/consent/size/hash;
gửi lại cùng file trả cùng receipt, không tạo bản sao. Client quality là dữ
liệu tự khai, vì vậy server vẫn gắn **UNVERIFIED / PENDING_GROUP_REVIEW**.

Đồng bộ về laptop kiểm SHA-256, giữ riêng người/split/phiên và không ghi đè file
khác nội dung. Nguồn nằm ở `data/raw/collection_cloud_v2/`; manifest version mới
ở `data/processed/collection_cloud/`, receipt cạnh file. Tự tải không train,
không thêm gallery, không thay nhãn/threshold/PAD hoặc dữ liệu pilot lịch sử.
Phiên trùng nguồn qua split bị manifest validator phát hiện.

```bash
# Chạy đồng bộ mỗi15 giây; khóa flock ngăn chạy trùng:
bash scripts/collection_sync.sh
# Hoặc tải một lần:
.venv/bin/python -m tools.collection_cloud pull
```

Khi có service `collection-cloud-sync.service` đang bật:

```bash
systemctl --user status collection-cloud-sync.service
journalctl --user -u collection-cloud-sync.service -n 20 --no-pager
systemctl --user stop collection-cloud-sync.service
```

Service chạy trong phiên đăng nhập laptop và cần Internet. Khi laptop tắt/mất
mạng, file vẫn ở kho web, đồng bộ tiếp khi tiến trình chạy lại; màn hình không
được báo đã tải về trước khi nhận receipt. Không coi trợ lý chat là tiến trình
giám sát liên tục. Chạy lại script nếu service/phiên đăng nhập đã dừng.

Sau khi nhóm review, dùng workflow collection_kit/member_files hiện có để tạo
manifest VERIFIED phù hợp, trích template và đánh giá riêng. Không dùng bộ test
để chọn threshold. Dữ liệu nguồn không tự thành nhãn LIVE hay trial PAD.

## Kiểm thử tái lập

```bash
node web/face-collection/build.mjs
node web/face-collection/test.mjs
node web/face-collection/test-quality.mjs
node web/face-collection/test-worker.mjs
node web/face-collection/test-sync.mjs
bash scripts/collect_web.sh
# Terminal khác, Chromium dùng camera giả lập:
node tests/collection_web_smoke.mjs
.venv/bin/python -m unittest tests.unit.test_collection_cloud -v
```

Trên laptop hiện tại: thay `node` bằng
`ELECTRON_RUN_AS_NODE=1 /opt/antigravity/antigravity` nếu Node chưa có trên PATH.

Baseline v1:621 Python test, chỉ hướng dẫn bằng chữ, tải ZIP thủ công. V2:
626 Python test, kiểm chất lượng tại thiết bị, upload riêng và pull có hash.
Worker fixture kiểm auth, người/split, consent, path, quality, size/hash,
idempotence, media riêng và xóa. Sync fixture kiểm mất mạng/retry, format truyền,
loại clip dở/quality kém và receipt tải về dự án. Chrome thực chạy model với
camera giả lập không có mặt và chặn quay/chụp. Các thao tác clip25s/ZIP dùng
quality fixture được tiêm riêng bằng DevTools, không có chế độ bypass trong app.

Fixture ghi EXAMPLE_ONLY, không đưa vào dataset thực hoặc báo cáo accuracy.
Chưa có phép thử người thật mới, chưa công bố cải thiện APCER/BPCER hay điểm số.

Đã kiểm tra trên **URL HTTPS thật**: model chạy với camera giả lập, no-face chặn
thu, luồng clip/ZIP bằng fixture qua. Probe R2 tạo/đọc/xóa một chuỗi kiểm tra,
không tạo file người dùng. Khởi tạo có **0 file từ người dùng**, chưa có dữ liệu
thật để tải/enroll. Service đồng bộ quan sát `active` và ghi nhận kho0 file.
Python626/626 qua, kiểm lại5 test downloader sau điều chỉnh HTTP client qua.
Proxy yêu cầu User-Agent của ứng dụng; Client đã khai báo và API thực hoạt động.
Log và trạng thái: `docs/evidence/collection-cloud-python-tests.txt`,
`docs/evidence/collection-cloud-verification.json`.
