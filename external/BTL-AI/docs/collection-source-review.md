# Kiểm tra nguồn E/V trước khi dùng cho dự án

Công cụ `tools.collection_review` cho phép tiếp tục xử lý những file nhóm đã
gửi về trong khi danh tính vẫn chờ nhóm kiểm tra. Nó giữ nguyên nhãn nguồn,
không đăng ký gallery đang chạy và không cấp quyền điều khiển.

```bash
.venv/bin/python -m tools.collection_review \
  --manifest data/processed/collection_cloud/manifest_<version>.json \
  --root data/raw/collection_cloud_v2 \
  --config config/team_members.yaml \
  --output outputs/collection_review_<version>
```

Output phải là thư mục mới. Mỗi lần chạy có phiên bản riêng; giữ nguyên các
lần lỗi. Tất cả kết quả và embedding nằm trong thư mục riêng tư bị Git bỏ qua.

## Xử lý và ranh giới sử dụng

- Đọc E01/E02 để thống kê chất lượng và chọn tối đa 40 vector ứng viên mỗi
  người. Chọn luân phiên theo session/pose để một clip đầu không chiếm hết
  bộ mẫu; giữ ngưỡng chống trộn người và chống trùng hiện có. Pose chỉ là
  vị trí mũi so với hai mắt, không phải góc quay đầu đã hiệu chuẩn.
- Dùng YuNet và SFace cùng checkpoint, căn chỉnh và ngưỡng trong
  `config/team_members.yaml`. Không train mạng, thay model hoặc hạ quality.
- V01/V02 chỉ dùng để chẩn đoán đối chiếu với nhãn người quay khai báo, không
  bổ sung vào mẫu E. Giữ UNKNOWN, lỗi, mất mặt, nhiều mặt và ảnh chất lượng thấp.
- T01/T02 chỉ được kiểm metadata/hash trong validator để chống rò rỉ; không
  decode, trích embedding hoặc chọn cấu hình dựa trên test.
- `candidate_vectors.npz` dùng schema riêng, runtime không thể đọc như gallery.
  Không đưa file này vào `--gallery`. `review.json` có nguồn, hash, phiên, pose,
  số mẫu, lỗi và kết quả V. `observations.json` lưu mọi observation lấy mẫu;
  `validation_matches.json` lưu score đối chiếu V, không chứa vector V.
- Mở `review.html` để xem bảng ảnh riêng tư theo phiên/pose; số ảnh dẫn tới
  nguồn và timestamp trong `contact_index.json`. Ảnh thu nhỏ chỉ phục vụ xem
  lại, không thay crop hay ảnh đầu vào model.
- Các nguồn vẫn UNVERIFIED. Trước đăng ký thật, nhóm phải xem nguồn ở thời
  gian trong provenance và xác nhận đúng người, không lấy dự đoán làm nhãn.
  Công cụ import VERIFIED cũ vẫn giữ điều kiện này.

## Sửa cách lấy mẫu WebM

Một WebM trình duyệt thực tế báo `CAP_PROP_FPS=1000` và frame count âm, trong
khi timestamp các frame đầu là 0, 34, 69, 105 ms. Lấy mỗi 700 ms bằng FPS
nominal chỉ cho 2 mẫu trong clip khoảng 45 giây. Hàm đọc file chung nay decode
tuần tự và lấy mẫu theo `CAP_PROP_POS_MSEC`, cách nhau ít nhất 700 ms.
Timestamp hỏng, lùi hoặc không tiến được báo lỗi; không đoán FPS để che lỗi.
Đây là timestamp trình chiếu video, không phải thời gian phơi sáng camera.
Các clip pilot/PAD và kết quả cũ không bị ghi lại bởi thay đổi này.

## Bước PAD tiếp theo

Theo yêu cầu chỉ dùng người có nguồn chất lượng cao, chạy bước chọn nguồn sau
audit; giữ nguyên toàn bộ nguồn còn lại ở chỗ cũ:

```bash
.venv/bin/python -m tools.collection_quality \
  --bundle outputs/collection_review_<version> \
  --manifest data/processed/collection_cloud/manifest_<version>.json \
  --root data/raw/collection_cloud_v2 \
  --output outputs/collection_high_quality_<version>
```

Quy tắc chọn nguồn được khai báo riêng: ít nhất 80% mẫu của một file qua các
gate hiện có, không có nhiều mặt hoặc lỗi file. Mốc 80% là protocol chọn nguồn
thu thập, **không phải ngưỡng LIVE/SPOOF mới hoặc kết quả hiệu chuẩn model**.
Một người cần còn ít nhất 20 vector ứng viên từ ít nhất 2 phiên E sau lọc; nếu
thiếu, tạm bỏ toàn bộ nguồn người đó khỏi bộ dùng tiếp. Không xóa file gốc,
không lấy V bù E, không đụng T. `sources.json` vẫn có nhãn UNVERIFIED;
`selection.json` ghi cả những nguồn bị loại và nguyên nhân. Vector còn lại
tiếp tục có schema riêng, chưa dùng được để cấp quyền.

Ảnh/video gốc sau review là **nguồn để tạo lượt trình diện**, chưa là bộ thử
PAD đã xác minh. Để thử PHOTO/REPLAY, cần webcam camera đích quay lại điện thoại
đang hiện ảnh hoặc PLAY video; PRINT cần tờ giấy thật. Người thật được quay
trực tiếp theo protocol LIVE. Cố định checkpoint MiniFASNetV2, crop, quality,
ngưỡng và temporal policy trước từng đợt, giữ log toàn bộ lượt và non-response.

APCER/BPCER/APNRR/BPNRR, FPS và latency của hệ thống PAD chỉ được tính trên
những lượt đó theo TEST.md. Không công bố accuracy hoặc hiệu quả chống giả mạo
từ mức khớp danh tính trên V, và không lấy nhiều frame cùng clip làm nhiều
lượt độc lập. Chưa có người ngoài nhóm thì chưa đo được false accept danh tính.
