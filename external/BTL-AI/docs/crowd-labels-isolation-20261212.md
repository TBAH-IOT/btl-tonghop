# TRUE / FALSE / SPOOF theo từng mặt: candidate tách claim giả mạo

Đã thêm chế độ thử nghiệm riêng để track ảnh có bằng chứng SPOOF tin cậy
không chặn nhầm track người thật cùng danh tính. **Đã có một phiên webcam mặt
thật và ảnh tĩnh, chưa nghiệm thu outsider/đám đông và chưa thay mặc định.**
[Kết quả camera: 148 frame TRUE và SPOOF đồng thời](crowd-isolation-camera-20261212.md).
Không ép UNKNOWN/PENDING thành một trong
ba nhãn để làm đẹp màn hình. Nhãn chuẩn là SPOOF, không phải SNOOF.

| Nhãn | Ý nghĩa |
|---|---|
| TRUE | Thành viên đã ổn định, temporal PAD LIVE hiện tại, không veto, tự vượt challenge và policy VERIFIED/ARMED còn hạn |
| FALSE | Người thật có PAD LIVE hiện tại, không khớp gallery ổn định; không chỉ là một identity UNKNOWN |
| SPOOF | Chuỗi bằng chứng PAD giả mạo trên chính track, còn hạn, đủ chất lượng |
| UNKNOWN / PENDING | Bằng chứng chưa đủ, mâu thuẫn, crop sai, mất mặt, chưa vượt challenge hoặc quyền chưa hợp lệ |

Một người thật và ảnh của chính người đó chỉ tạo hai loại trình diện. Cần
người ngoài gallery đồng ý tham gia để kiểm chứng FALSE thực tế và đủ ba loại
cùng khung. Test giả lập không thay cho bằng chứng này. Chưa có người ngoài,
không dùng hình người ngẫu nhiên hoặc kết quả UNKNOWN làm nhãn FALSE thật.

## Chạy riêng candidate

```bash
bash scripts/crowd_candidate.sh --seconds 60
```

Script dùng gallery/config/checkpoint/profile hiện tại và thêm cờ tường minh
`--isolate-confirmed-spoof`. CLI chỉ cho phép với `auth --crowd-labels` và một
temporal profile đã chọn. `scripts/crowd.sh` vẫn dùng policy chặn trùng cũ.
Chỉ lưu JSON/JSONL; không tự lưu ảnh/video/crop, không phát command.

Nhật ký ghi rõ candidate đang bật và timestamp policy để có thể replay chính
xác những lượt mới. Sau thay đổi runtime phải tạo session/setup/hash mới;
không nối vào run cũ hoặc sửa kết quả/ground truth đã ghi.

## Thay đổi có kiểm soát

`current_spoof_keys` chỉ loại một claim khỏi counter trùng danh tính khi:

- Đúng track ID/epoch hiện tại, ACTIVE, frame còn mới; một bbox ứng với đúng
  một detection, quality GOOD, confidence đạt ngưỡng hiện có.
- Raw PAD hiện tại SPOOF và score không vượt ngưỡng SPOOF hiện có; temporal
  cũng SPOOF, veto đúng boolean true và reason SUSTAINED_SPOOF.
- Deadline PAD chưa hết và không vượt cửa sổ quan sát hợp lệ; challenge của
  track này đã CANCELLED, không có deadline xác thực hoặc prompt/step còn sót.

Không dùng gray-zone, giữ nhãn qua quality skip, một frame negative đơn lẻ,
SPOOF hết hạn, crop chứa người khác hoặc trạng thái mâu thuẫn để loại claim.
Mọi trường hợp đó khôi phục chặn trùng. Track bị loại chỉ mang bằng chứng âm,
không được cấp quyền. Track người thật còn lại vẫn phải tự đạt toàn bộ điều kiện
TRUE; candidate bổ sung kiểm temporal LIVE hiện tại/no-veto vào policy.

Nếu một track đang ARMED mà claim trùng không còn được loại một cách hợp lệ,
policy thu hồi và yêu cầu safe stop như cũ; token challenge cũ vẫn bị chặn.
Mất track/đổi epoch không chuyển quyền sang ảnh hoặc outsider. Chưa loại
veto, nới TTL, hạ ngưỡng hay dùng majority vote.

## Regression và ablation offline

[693 test PASS](evidence/crowd-isolation-20261212-tests.txt), tăng từ baseline
676. Test mới gồm metadata âm sai/hết hạn/mâu thuẫn, mất liên kết, duplicate
bbox/key, PAD LIVE còn veto, thiếu challenge, tái xuất hiện claim trùng gây thu
hồi/token block, real rời khung, CLI/session wiring và replay không sửa nguồn.

Pipeline với **đầu vào detector/encoder/PAD/challenge giả lập**, tracker và
policy thật, trả ba track TRUE/FALSE/SPOOF đúng bbox khi ảnh và người thật cùng
claim xuan_huan. Baseline cũ tiếp tục khóa ca này theo test riêng. Đây là kiểm
chức năng và ranh giới quyền, không phải ba lượt thực nghiệm hoặc accuracy.

Replay cùng 4607 frame từ năm log đã có, giữ toàn bộ identity/PAD/challenge:

| Session | Frame | TRUE baseline | TRUE candidate | Baseline lệch nhãn log gốc |
|---|---:|---:|---:|---:|
| 013019, real đơn | 1231 | 409 | 409 | 0 |
| 013344, ảnh điện thoại đơn | 1057 | 0 | 0 | 0 |
| 013702, hai mặt chưa rõ | 828 | 7 | 7 | 0 |
| 055703, mixed R001 | 757 | 0 | 0 | 0 |
| 060055, mixed R002 | 734 | 0 | 0 | 0 |

Các số TRUE là quan sát track, không phải trial độc lập. Bảy TRUE ở session
013702 được người thử gán cho mặt thật; không có pixel để xác minh độc lập.
Không có TRUE/control trên các track ảnh đã được người dùng xác nhận trong
các log này. **Candidate không cải thiện kết quả mixed trên dữ liệu đã ghi:**
crop và challenge chưa đủ; không tuyên bố giảm non-response từ bảng này.

[Ablation ba biến thể](evidence/crowd-isolation-20261212-ablation.json) tách
baseline → chỉ thêm kiểm temporal LIVE/no-veto → kiểm đó cộng loại claim SPOOF.
Thêm guard giảm CHALLENGE 520→507 ở session 013702 và 60→52 ở 060055; không
đổi nhãn TRUE. Bước loại claim không đổi nhãn nào thêm trong các log này.
Không gộp hai thay đổi rồi quy toàn bộ tác dụng cho loại claim.

Log cũ chưa ghi clock policy chính xác; replay dùng clock sau suy luận của
track cuối, nêu rõ APPROXIMATE. Baseline khớp nhãn toàn bộ không chứng minh
clock tương đương ở mọi biên deadline hoặc auth reason. Log mới ghi clock
policy để khắc phục giới hạn này. Tool không chạy model, tạo/xóa dữ liệu mặt,
hoặc sửa nhãn. [Replay baseline/candidate ban đầu](evidence/crowd-isolation-20261212-replay.json).

## Còn phải kiểm chứng

Đã có một capture candidate với mặt thật và ảnh tĩnh, 10,897 FPS, còn UNKNOWN
và kết thúc UNKNOWN; báo cáo riêng ở liên kết đầu tài liệu. Chưa có người ngoài
gallery, video giả mạo hoặc nhiều người thật đổi chỗ. Replay không thay phép
đo camera. Không báo APCER/BPCER/APNRR/BPNRR hay FAR từ các session mixed vì
thiếu ground truth độc lập và protocol phù hợp.

Crop 2,7/min2,0, chất lượng và checkpoint MiniFASNetV2/SFace/YuNet giữ nguyên.
Các lỗi [crop hai mặt](crowd-mixed-20261212.md) vẫn có thể khiến cả hai UNKNOWN.
Cần canh từng mặt khoảng 140–180 px cao và tách xa như mục tiêu bố trí, rồi
đo lại; kích thước đó không phải bằng chứng PAD hoặc bảo đảm TRUE/SPOOF.

Policy/evidence helper chỉ dùng hợp đồng per-track và clock truyền vào, không
phụ thuộc webcam, SPI hoặc nền tảng. Chưa benchmark Jetson/IP camera. Mặc định
cũ giữ nguyên để đối chiếu; candidate là thay đổi cần validation thực tế.
