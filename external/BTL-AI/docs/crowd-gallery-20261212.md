# Gallery và nhãn từng khuôn mặt — 12/12/2026

Đã tạo gallery vận hành riêng cho ba danh tính được người dùng xác nhận đúng
người và đồng ý sử dụng trong dự án: `xuan_huan`, `anh_hao`, `van_hoang`.
Mỗi người 40 template SFace, tổng 120; chỉ lấy từ các phiên E đã lọc chất lượng.
Không train/fine-tune, thay checkpoint, preprocessing, quality gate hoặc ngưỡng.
Nhật Trung chưa được đăng ký vì nguồn chất lượng chưa đạt; file gốc vẫn giữ.
Gallery legacy `member_001` không bị đổi hoặc gộp vào gallery mới.

**Trạng thái: phần mềm đã kiểm thử, chưa nghiệm thu đám đông thật.** Các test
dùng detector/PAD/challenge giả lập không được tính là lượt webcam/PAD mới.
Không chuyển kết quả PAD 80 lượt thành accuracy của luồng nhận diện này.

Cập nhật sau hai lượt webcam người thật: đã tái lập và sửa lệch mốc deadline
giữa challenge và policy, [báo cáo và 676 regression](crowd-clock-fix-20261212.md).
Hai lượt trước sửa chưa có TRUE và được giữ nguyên. Trên bản sửa đã quan sát
TRUE ở phiên người thật và SPOOF ở phiên ảnh điện thoại; ca mặt thật cạnh ảnh
chưa nghiệm thu vì detection ảnh chưa ổn định.
[Log, giới hạn và ablation ID hiển thị](crowd-framing-20261212.md).

Đã có [candidate tách claim SPOOF hiện tại](crowd-labels-isolation-20261212.md)
để thử riêng TRUE người thật cạnh ảnh cùng danh tính. Chạy
`bash scripts/crowd_candidate.sh --seconds 60`; mặc định dưới đây giữ nguyên.
693 regression PASS; chưa dùng test giả lập hoặc replay làm nghiệm thu webcam.

## Chạy trên webcam laptop

Từ terminal ở thư mục gốc dự án:

```bash
bash scripts/crowd.sh --seconds 90
```

Hoặc từ thư mục bất kỳ:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/crowd.sh" --seconds 90
```

Script chọn `config/crowd_auth.yaml`, gallery
`data/processed/gallery_crowd_v1/members.npz`, profile `temporal_negative_latch`
và lớp nhãn `--crowd-labels`. Gallery thiếu/trống bị chặn trước khi mở camera.
Không chọn RTSP hoặc latest-frame trong bước này. Camera/device và cấu hình
khác có thể thay tường minh bằng CLI; giữ tham số model khi so nguồn ảnh.

Mặc định chỉ lưu JSON/JSONL trong `logs/private/`, không ghi ảnh, crop, âm thanh
hoặc video. Nhấn Q/ESC để thoát. Mỗi lần chạy tạo session mới; camera được đóng
và quyền được thu hồi khi dừng/lỗi. Không có backend cử chỉ hoặc lệnh động cơ.

## Ý nghĩa các nhãn

| Nhãn | Điều kiện | Quyền |
|---|---|---|
| TRUE | Mặt hiện tại rõ, nhận đúng người đã đăng ký qua đủ frame, temporal PAD LIVE không veto, vượt challenge ngẫu nhiên và policy VERIFIED/ARMED còn hạn | Chỉ quyền xác thực của track đó; chưa phát lệnh |
| FALSE | Không khớp gallery với reason BELOW_THRESHOLD qua đủ frame, mặt hiện tại rõ, temporal PAD LIVE còn hạn | Không cấp quyền |
| SPOOF | Temporal có chuỗi bằng chứng giả mạo hợp lệ trên đúng track, còn hạn | Không cấp quyền |
| PENDING | Đang tích lũy danh tính hoặc chờ/vượt thử thách | Không cấp quyền |
| UNKNOWN | Mờ/nhỏ, thiếu context, score chưa rõ, mất mặt, stale, đổi epoch, danh tính mơ hồ hoặc bằng chứng PAD mâu thuẫn | Không cấp quyền |

Tên chính xác là `SPOOF`, không phải `SNOOF`. FALSE là **không khớp danh sách
đã đăng ký**, không phải bằng chứng chắc chắn người đó không thuộc nhóm ngoài
đời. Người trong nhóm chưa có template đủ chất lượng có thể không được nhận.
Không coi mọi UNKNOWN là FALSE và không ép mọi ảnh/điện thoại thành SPOOF.

Từng khung mặt có ID/epoch riêng. Người cầm ảnh và mặt trên ảnh có thể tạo hai
track; không suy người cầm ảnh là SPOOF chỉ từ mặt trên giấy. Model PAD dự đoán
từ dữ liệu ảnh; không có bộ phát hiện điện thoại/giấy bảo đảm tất cả tình huống.

TRUE không xuất hiện chỉ vì match ảnh thành viên. Khi có hướng dẫn quay đầu,
thành viên thực hiện theo mũi tên/chữ trên preview; ảnh phản chiếu được xử lý
theo hướng hiển thị. Chưa vượt challenge vẫn PENDING.

## Các phép thử trực tiếp cần thực hiện tiếp

Chỉ thử với người đồng ý tham gia. Bắt đầu một thành viên đã đăng ký và một
hoặc hai người **chưa đăng ký**; không dùng Hào/Hoàng làm outsider trong gallery này.

| Ca | Bố trí | Cần quan sát/log |
|---|---|---|
| C01 | Thành viên ở giữa; outsiders hai bên, mặt rõ/tách nhau | TRUE đúng thành viên sau xác thực; outsiders FALSE nếu đủ bằng chứng |
| C02 | Đổi thứ tự, member ở hậu cảnh, outsider gần camera | Không chỉ chọn mặt lớn nhất; không chuyển danh tính/quyền |
| C03 | Member rời hình rồi quay lại; người khác đứng vào vị trí | Thu hồi quyền ngay khi mất bằng chứng; tái xác thực |
| C04 | Đi ngang/cắt nhau, che mặt, mặt nhỏ hoặc mờ | UNKNOWN/PENDING khi chưa chắc, không giữ TRUE cũ |
| C05 | Outsider cầm ảnh in/ảnh điện thoại/video member | Mỗi mặt có kết quả riêng; ảnh SPOOF khi có bằng chứng, không mượn quyền người cầm |
| C06 | Member thật và ảnh của chính mình cùng xuất hiện | Giữ chặn trùng danh tính; không chọn ngẫu nhiên một track để cấp quyền |

Thử C01–C04 trước rồi mới trình diện ảnh/video. Với attack, khai bố trí trước
và xác nhận video PLAY liên tục sau lượt. Ghi số người, vai trò, khoảng cách,
ánh sáng và mọi sự cố; không đổi nhãn gốc để làm đẹp số liệu. Chưa có mặt thật
ngoài nhóm thì chỉ chẩn đoán được member/ảnh, không nghiệm thu FALSE outsider.

**Giới hạn hiện tại:** crop PAD 2.7/min2.0 có thể chứa mặt kế bên. Gate
`PAD_CROP_OTHER_FACE` sẽ chặn khi phát hiện giao nhau, nên người đứng sát nhau
có thể UNKNOWN. Hai track cùng claim một identity đều bị policy khóa; ngay cả
khi một track là ảnh SPOOF, chưa nới policy này để bật TRUE cho người còn lại.
Chưa có phép đo recall/ID-switch/false permission trong crowd; không cam kết
nhận ra một số lượng người bất kỳ ở 640×480 hoặc khi bị che hoàn toàn.

## Gallery và đối chiếu file V

`tools.publish_collection_gallery` kiểm hash source/model/config, đối chiếu từng
vector và provenance với audit gốc, yêu cầu xác nhận danh tính/đồng ý sử dụng gắn
với đúng snapshot, và xuất thư mục mới không ghi đè. Manifest xác nhận mới chỉ
gồm nguồn E/V; nguyên nhãn UNVERIFIED trong snapshot cũ vẫn giữ. V/T không được
đưa vào template. T không decode; không đọc dữ liệu mặt ngoài máy cục bộ.

| Danh tính | Template E | File V được chọn | Mẫu V khớp đúng | LOW_QUALITY |
|---|---:|---:|---:|---:|
| xuan_huan | 40 | 11 | 181 | 0 |
| anh_hao | 40 | 2 | 70 | 1 |
| van_hoang | 40 | 16 | 341 | 25 |
| Tổng | 120 | 29 | 592 | 26 |

Đây là chẩn đoán trên nguồn V đã qua chọn chất lượng, các frame tương quan,
không có outsider, không phải accuracy tổng quát hoặc phép đo PAD/đám đông.
Không suy false accept bằng 0 từ bảng này. Không sửa ngưỡng theo kết quả V.
APCER/BPCER/APNRR/BPNRR, nhận nhầm outsider, lệnh sai chủ thể, FPS webcam và độ
trễ xác thực đầu tiên của luồng mới đều **NOT_MEASURED** cho đến khi có trial.

Đường dẫn riêng tư: `outputs/crowd_gallery_20261212/` có xác nhận người dùng,
diagnostics V và hash; `data/processed/gallery_crowd_v1/` có gallery, provenance
và manifest E/V được xác nhận. `outputs/crowd_active.json` chỉ đến cấu hình hiện tại.
Không đưa NPZ/ảnh/video hoặc các file này vào Git công khai.

## Regression và toàn vẹn

- Trước thay đổi: [645 PASS](evidence/crowd-gallery-20261212-baseline-tests.txt).
- Sau thay đổi: [671 PASS](evidence/crowd-gallery-20261212-tests.txt), gồm
  publish thiếu xác nhận, sai split, thay source/vector/config, chống ghi đè;
  TRUE cần đủ mọi lớp; FALSE cần nonmatch ổn định; SPOOF ưu tiên; veto không bị
  đa số LIVE ghi đè; stale/epoch/blur/duplicate; ba mặt TRUE/FALSE/SPOOF, member
  rời hình và claim trùng identity; kiểm CLI/log/UI không mở camera thật.
- Nhãn và bảng hướng dẫn nằm cạnh hình camera để tránh che khuôn mặt. Đã render
  kiểm tra giao diện bằng hình trống có hộp EXAMPLE_ONLY, không có ảnh người.
- [Số liệu và hash](evidence/crowd-gallery-20261212-summary.json): 12 file được
  bảo vệ giữ nguyên, gồm gallery cũ, checkpoint, cấu hình nền, snapshot chọn nguồn
  và CSV/frame log 80 lượt. Không nối tiếp run đã freeze bằng fingerprint mới.

Lớp nhãn chỉ đọc kết quả sau AuthorizationPolicy, không tự cấp quyền hoặc phát
byte. Thêm trường counter nonmatch và temporal PAD độc lập để không nhầm
identity UNKNOWN với người giả. Stage auth/liveness cũ không tự bật UI crowd;
phải chọn lệnh/flag tường minh. Thay đổi runtime cần run validation mới trước
khi báo cáo kết quả webcam. Không dùng số unit test thay số lượt thực nghiệm.
