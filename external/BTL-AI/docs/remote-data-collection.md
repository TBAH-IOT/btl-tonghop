# Thu dữ liệu từ xa cho bốn thành viên

Cập nhật 10/12/2026: đã có nguồn của cả bốn người. Bước xử lý tiếp theo là
[kiểm chất lượng E/V và tạo bộ mẫu ứng viên riêng](collection-source-review.md).
Giữ dữ liệu chờ nhóm xác minh, giữ T01/T02 và gallery đang chạy riêng.

**Đã có trang thu theo hướng dẫn:** [Mở phòng thu](https://face-collection-huan-20261209.genialseahorse2.chatgpt.site).
Chọn tên, quay từng phiên; có kiểm tra chất lượng và tùy chọn gửi vào kho riêng
để đồng bộ về laptop theo yêu cầu mới. [Cách dùng hiện tại](collection-cloud.md).

Cập nhật lịch sử 09/12/2026: người dùng xác nhận lúc đó chỉ có dữ liệu Huấn; ba người còn
lại chưa gửi. Chưa xác nhận gallery member_001 thuộc ai. Không đổi tên template
cũ. Không coi ảnh/video gửi về là bằng chứng đã xác thực trực tiếp trên webcam.

## Mục tiêu trước mắt

Tạo 20–40 template SFace **khác nhau và đủ chất lượng** mỗi người; giữ encoder
pretrained. Đây là đăng ký gallery, không train mạng nhận diện từ đầu. PAD
MiniFASNetV2 giữ checkpoint hiện có, dùng lượt trình diện thật để validation.
Bộ bốn người/ít thiết bị chưa đủ để hứa fine-tune PAD tổng quát hoặc điểm tối đa.
Đề bài còn yêu cầu chủ thể tay/cử chỉ và SPI thật; dữ liệu mặt chỉ là một phần.

OpenCV mô tả riêng detection, căn chỉnh, trích feature và matching:
[YuNet/SFace](https://docs.opencv.org/4.13.0/d0/dd4/tutorial_dnn_face.html).
Upstream PAD nhấn mạnh tính phụ thuộc camera/ngữ cảnh:
[MiniVision](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing).
Các số lượng/thời lượng dưới đây là protocol khởi đầu cho nhóm, không là yêu
cầu chính thức của hai model hoặc bảo chứng accuracy.

## 1. Mỗi người nhận đúng mã của mình

Gói sẵn để gửi qua kênh nhóm nằm ở `outputs/remote_collection_packets_20261209/`:
`xuan_huan.zip`, `anh_hao.zip`, `van_hoang.zip`, `nhat_trung.zip`. Mỗi gói chỉ có
hướng dẫn và sáu phiếu session trống của đúng người, chưa có ảnh/video. Không tự
gửi ra ngoài. Gửi đúng gói cho đúng người; họ có thể gửi E01/E02 trước.

| Người | face_identity | Thư mục |
|---|---|---|
| Xuân Huấn | xuan_huan | xuan_huan/ |
| Anh Hào | anh_hao | anh_hao/ |
| Văn Hoàng | van_hoang | van_hoang/ |
| Nhật Trung | nhat_trung | nhat_trung/ |

Người quay tự xác nhận tên/mã và đồng ý dùng cục bộ cho bài tập; nhóm kiểm tra
lại trước import. Không tự nhận diện tên bằng model để tạo ground truth. Không
cần gửi giấy tờ cá nhân. Người ngoài nhóm dùng outsider ID riêng, không đưa vào
gallery. Presenter là người cầm/trình diện thực tế, có thể khác face_identity;
không biết thì để trống, không tự gán người vận hành thành thành viên.

## 2. Gói quay nhận diện — gửi hướng dẫn này cho từng người

1. Dùng camera gốc, ưu tiên webcam laptop hoặc camera trước, 1080p/30 FPS nếu
   thiết bị có. Nếu chỉ 720p vẫn gửi file gốc; không upscale. Tắt beauty/filter,
   portrait blur, sticker và background replacement. Cố định máy ngang tầm mắt.
2. Nền đơn giản, ánh sáng đều phía trước; tránh cửa sổ sáng sau đầu. Có đủ đầu,
   tai, cằm và vùng vai. Một người trong khung, không gương hoặc ảnh mặt ở nền.
   Mặt rõ nét, ưu tiên chiều cao khoảng 200–500 px trong file1080p; đây là gợi ý
   bố cục, công cụ vẫn kiểm quality thật sau decode. Không crop chỉ còn khuôn mặt.
3. Quay mỗi clip khoảng 40–60 giây: 10s chính diện, quay trái nhẹ 5–10s,
   trở giữa, quay phải nhẹ 5–10s, hơi ngẩng/cúi, biểu cảm tự nhiên, tiến/lùi
   nhẹ. Không xoay nghiêng hoàn toàn hoặc chuyển động nhanh. Quay với kính nếu
   thường đeo; thêm clip không kính nếu muốn hỗ trợ cả hai. Tránh kính phản sáng.
4. Xem lại file gốc trên máy: khuôn mặt không bị cắt, không nhòe liên tục, không
   quá tối. Nếu clip lỗi, giữ ghi chú và quay clip mới; không kéo dài video trùng
   lặp để tăng số lượng. Nếu không quay được video, gửi khoảng 30–50 ảnh gốc
   khác nhau, không burst frame gần giống, có ít nhất hai phiên.
5. Gửi file gốc dạng **file/tài liệu** hoặc gói zip riêng qua kênh nhóm đã thống
   nhất. Tránh gửi kiểu ảnh/video nén trong chat. Không resize, chụp lại màn hình,
   dùng ảnh AI hoặc tải ảnh người khác. Giữ nguyên tên clip cho provenance.
6. Mỗi phiên điền thiết bị, ngày/giờ, ánh sáng, kính, split và ghi chú. Không gửi
   face data vào repo công khai. Bản web v2 chỉ gửi vào kho riêng khi người quay
   đồng ý; dữ liệu sau đó được tải về dự án, luôn chờ nhóm xác minh.

## 3. Chia phiên trước khi trích frame

Mỗi người có sáu phiên; có thể thu tuần tự, nhưng đổi phiên thật (thời điểm,
ánh sáng, vị trí hoặc thiết bị) và ghi ngày chính xác. E01/E02 có thể cùng ngày
khác phiên; validation/test nên vào ngày khác khi có điều kiện. Chưa quay được
thì để trống và ghi CHƯA THU; không copy clip đổi tên làm phiên mới.

| Split | Phiên/người | Dữ liệu đề nghị | Dùng làm gì |
|---|---|---|---|
| enroll | E01, E02 | mỗi phiên 1–2 clip40–60s, góc/biểu cảm vừa phải | chọn tối đa40 template/người |
| validation | V01, V02 | mỗi phiên 2–3 clip20–30s và 2–3 ảnh gốc; normal, hơi thiếu sáng, khoảng cách khác | xem lỗi, chọn policy/ngưỡng nếu có bằng chứng |
| test | T01, T02 | clip/ảnh mới tương tự validation, giữ riêng trước tuning | kết quả cuối sau khi chốt |

Không chia random frame một clip vào cả ba split. Giữ source asset/phiên và
hash file để phát hiện copy đổi tên. Nếu đã xem/tune bằng T01, ghi nhận và thu
phiên test mới. Bốn danh tính đều có enroll/validation/test là hợp lý cho nhận
diện nhóm; đánh giá PAD tổng quát còn cần người/thiết bị/nguồn giữ riêng rộng hơn.
Đừng gọi nhiều nghìn frame liền kề là nhiều nghìn lượt độc lập.

## 4. Nhãn cho video gốc và trình diện giả

| File thực sự ghi gì | presentation_type | Nhãn PAD |
|---|---|---|
| camera quay trực tiếp người thật; raw source chưa kiểm thủ tục | ORIGINAL_VIDEO / ORIGINAL_IMAGE | chưa đưa vào official PAD |
| camera quay trực tiếp người thật theo protocol đã kiểm | LIVE | LIVE |
| webcam quay **màn hình điện thoại** đang hiện ảnh tĩnh | PHONE_PHOTO | SPOOF |
| webcam quay **màn hình điện thoại** đang PLAY video | REPLAY_VIDEO | SPOOF |
| webcam quay tờ giấy in vật lý | PRINT | SPOOF |
| không chắc nguồn/thủ tục | UNVERIFIED | không đưa vào test chính thức |

MP4 người bạn tự quay là ORIGINAL_VIDEO; mở trực tiếp file đó không tạo replay
attack. Ảnh chụp tờ giấy được mở trên điện thoại vẫn là PHONE_PHOTO khi webcam
quay màn hình. Chỉ gán PRINT cho giấy vật lý. Tránh dùng codec/đuôi file để đoán
thật/giả. `face_identity` là ai trong ảnh, không phải danh tính người cầm máy.

## 5. Thu PAD có ích nhất khi chỉ một người vận hành

Nhận ảnh gốc và clip gốc của cả bốn người rồi dùng điện thoại hiện có để trình
diện trước **camera đích**. Nếu hiện chỉ có webcam laptop, ghi tên camera đó;
đến Nano/IP camera phải thử lại, không chuyển số liệu laptop thành kết quả Nano.

- LIVE của người vận hành: 10 lượt theo protocol50. Nếu người vận hành không
  thuộc nhóm, PAD vẫn có thể LIVE, identity phải UNKNOWN và authorization DENY.
- Ảnh điện thoại: mỗi face_identity5 lượt =20. Dùng ảnh khác nhau khi có; nếu
  lặp một nguồn, ghi cùng source_asset_id. Giữ rõ vùng mặt, mức phóng và độ sáng
  màn hình cố định trong cùng phép so khoảng cách.
- Replay: mỗi face_identity5 lượt =20, PLAY liên tục trước và suốt cửa sổ đo;
  kiểm video không tự dừng hoặc màn hình tắt. Mặt thật người cầm ở ngoài khung.
- Không có ảnh in: PRINT=NOT_TESTED. Có ảnh in thì làm protocol phụ, không tạo
  kết quả PRINT từ ảnh điện thoại. Một lượt nhiều mặt của protocol solo giữ
  UNKNOWN và retry có ID mới.
- Có thể nhờ từng người ở xa tự quay webcam lúc họ đứng thật hoặc đưa điện thoại/
  giấy vào trước camera; cần ghi capture_camera, device trình diện, ánh sáng,
  session, source asset và video webcam liên tục. Đây là dữ liệu camera của họ,
  cần tách khỏi kết quả camera đích và không khẳng định đã xác thực tại laptop bạn.

Để fine-tune PAD về sau, thu nhiều phiên/ngày, điều kiện sáng, khoảng cách,
thiết bị hiển thị/camera và cả LIVE/ảnh/replay tương ứng; tách cả **recording
session và source attack** trước khi trích frame. Tách thêm camera/display/người
ở tập test khi có. Chỉ cân nhắc train khi baseline/preprocessing đã kiểm đúng,
bộ validation có đủ tình huống lỗi lặp lại, và còn test độc lập. Không đặt số
frame/loss tùy ý làm bảo chứng. Ưu tiên giảm non-response và đo false accept.

## 6. Công cụ đã có trong repo

Đã tạo bộ thư mục cục bộ `data/raw/remote_collection_v1/`; tạo lại nơi khác bằng:

```bash
.venv/bin/python -m tools.collection_kit create --output data/raw/remote_collection_v2
```

Trong mỗi `person/enroll/E01/`, `enroll/E02/`, `validation/V01,V02`, `test/T01,T02`
có `session.json`. Chép file vào đúng thư mục, điền camera/ngày/ánh sáng; sau khi
review đúng người và họ đồng ý, đổi hai giá trị `identity_confirmed` và
`consent_to_local_project_use` thành true. Không đổi thư mục split để đưa test
vào enroll. Công cụ xuất nhãn ORIGINAL_IMAGE/ORIGINAL_VIDEO cho file nhận về.

```bash
.venv/bin/python -m tools.collection_kit manifest --root data/raw/remote_collection_v1 --output data/manifests/remote_v1.json
.venv/bin/python -m tools.member_files validate --root data/raw/remote_collection_v1 --manifest data/manifests/remote_v1.json
```

Khi chưa có file/phiếu review, lệnh manifest chủ động báo chưa có asset. Đây là
trạng thái khởi tạo kit cũ; nguồn web mới dùng manifest riêng ở hướng dẫn trên.
Không cần quay lại dữ
liệu Huấn cũ nếu đủ nguồn gốc, nhưng nên thu E/V/T mới để có split rõ ràng.

Import xem trước, chỉ định đúng thành viên, không tự ghi gallery đang dùng:

```bash
.venv/bin/python -m tools.member_files prepare --config config/team_members.yaml --root data/raw/remote_collection_v1 --manifest data/manifests/remote_v1.json --member xuan_huan --output data/processed/review_xuan_huan_v1
```

Giới hạn mặc định20–40 mẫu; report ghi giữ/loại, pose và provenance, nhiều mặt
bị đánh dấu cần review, không tự chọn mặt to nhất. Công cụ kiểm số mẫu tối thiểu;
không làm đủ bằng mẫu mờ/trùng. Kiểm `review.json` và mở lại source/frame ở thời
gian ghi trong provenance để xác nhận đúng người. Candidate còn là dữ liệu riêng.

Publish có xác nhận identity, tạo **thư mục gallery phiên bản mới**:

```bash
.venv/bin/python -m tools.member_files publish --config config/team_members.yaml --bundle data/processed/review_xuan_huan_v1 --confirm-identity xuan_huan --base-gallery data/processed/members.npz --output data/processed/gallery_team_v1
```

Đối với anh_hao, van_hoang, nhat_trung: chạy prepare đúng `--member`/output mới;
then publish dùng gallery version trước ở `--base-gallery …/members.npz` và
output version kế tiếp. Legacy member_001 giữ nguyên, không tự đổi tên thành
xuan_huan. Phiên bản cuối có `members.npz` và `provenance.json`; dùng `--gallery`
của CLI ứng dụng để chọn cùng gallery ở members/liveness/auth.

```bash
.venv/bin/python -m tools.member_files evaluate --config config/team_members.yaml --gallery data/processed/gallery_team_v4/members.npz --root data/raw/remote_collection_v1 --manifest data/manifests/remote_v1.json --output reports/recognition_files_v1.json
```

Đánh giá file chỉ lấy validation/test verified, kiểm chồng content/source/phiên
với provenance gallery. UNKNOWN/NO_FACE/LOW_QUALITY/MULTI_FACE giữ nguyên trong
kết quả. Không gọi đó là bằng chứng cả bốn người đã trực tiếp vượt PAD/challenge.

## Tin nhắn ngắn để gửi từng bạn

> Bạn quay giúp mình dữ liệu mặt cho bài tập nhóm. Mã của bạn: **[ID đúng]**.
> Dùng camera gốc, tắt filter/làm đẹp, một mình trong khung, sáng đều, thấy trọn
> đầu và vai. Mỗi clip40–60s: chính diện, quay trái/phải nhẹ, hơi ngẩng/cúi,
> biểu cảm tự nhiên. Quay 2 phiên đăng ký riêng; thêm phiên validation và test
> mới, đừng copy clip. Gửi file gốc dạng tài liệu/zip kèm ngày, thiết bị, ánh
> sáng, có kính không và xác nhận cho dùng cục bộ trong bài tập. Mình sẽ gửi
> thư mục E/V/T tương ứng. Nếu có khó khăn, gửi trước E01/E02 và báo phần chưa quay.
