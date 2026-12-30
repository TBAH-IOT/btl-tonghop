# Huấn-only gallery, crowded framing and tracking — 13/12/2026

Chế độ thử chỉ đăng ký `xuan_huan`; gallery ba người và gallery `member_001`
được giữ nguyên. Template được sao chép, không train hoặc đổi checkpoint.
Chạy bản gốc bằng `bash scripts/crowd_huan_only.sh --seconds 90`.

## Kết quả và giới hạn

Sáu lượt ad-hoc có [số liệu, hash log và FPS riêng](evidence/crowd-huan-only-20261213-summary.json).
Không cộng vào bộ PAD 80 lượt. Những bộ đếm nhãn là quan sát từng track,
không phải số trial độc lập. Chưa đủ ground truth từng frame để tính detection
recall, FAR, APCER/BPCER hoặc APNRR/BPNRR cho cảnh nhiều người này.

Hai lượt khai có ít nhất bốn người và điện thoại chỉ phát hiện tối đa ba/bốn
mặt. Hai phiên chụp chẩn đoán được đồng ý riêng, mỗi phiên tối đa 10 PNG cục bộ:
ảnh xem được chủ yếu có hai mặt thật rõ, một người bị che, điện thoại chỉ xuất
hiện cuối phiên sau. Người dùng sau đó xác nhận đúng camera và sẽ đứng ra để
lộ mặt. Không sửa khai báo hoặc log cũ để hợp với ảnh chẩn đoán.

Lượt cuối `20261213T052621-724d9003`: **978 frame / 90,010 giây, 10,866 FPS**;
có hai mặt và hai ID trong toàn bộ lượt. ID 2 có 54 quan sát TRUE, ID 1 có
935 FALSE; cùng TRUE/FALSE ở 54 frame. Người dùng xác nhận đúng ID 2 Huấn,
ID 1 người thật còn lại và thực tế lượt này chỉ có hai người. Có 767 PENDING,
200 UNKNOWN, không SPOOF. Cuối lượt Huấn UNKNOWN; không gọi đây là thành công
4 người + điện thoại hoặc minh chứng chống giả mạo mới.

ID 2 có raw PAD LIVE 891, UNCERTAIN 85, SPOOF 2. Frame 925 (84,287 giây từ
frame đo đầu) có live-score 0,114018 kích hoạt veto; frame 927 có 0,178051.
Continuity epoch luôn 0. Policy hiện tại giữ mâu thuẫn, không tự bỏ veto hoặc
đổi các UNKNOWN thành TRUE. Bỏ thử thách và giữ nguyên policy này là hai việc
khác nhau; các lượt ở tài liệu này vẫn có thử thách.

## Nguyên nhân đã có bằng chứng

- `PAD_CROP_OTHER_FACE` là vùng context chứa mặt khác, dù các bbox mặt có thể
  tách nhau. Một mặt cao hơn 239,5 pixel không đủ context tối thiểu 2× trong
  ảnh 480 pixel. Chưa có căn cứ bỏ chặn này hoặc hạ ngưỡng chất lượng.
- Hai mặt điện thoại ở cuối bộ chẩn đoán sau có `LOW_CONFIDENCE`; một trường
  hợp vẫn không thể tách context ở scale 2,0. Không ép chúng thành SPOOF.
- ID mới xuất hiện khi mất detection, quá hạn phục hồi hoặc liên kết mơ hồ.
  Matching Huấn không đồng nghĩa challenge đã xong hoặc có quyền hiện tại.

## Các thay đổi và ablation

Giao diện có chữ đậm viền tối, hiển thị danh tính khớp cạnh nhãn đang chờ và
bảng từng track gọn cho năm mặt. Lookup danh tính dùng cả ID và epoch; pixel
đầu vào model không thay đổi. Không dùng nhãn hiển thị để phát lệnh.

Thử riêng `reacquire_max_ms: 500` thay 300 trong
`config/crowd_huan_recovery_candidate.yaml`. Các tham số khác bằng bản gốc.
Replay cùng detection/timestamp của hai log: số ID 15→10 và 29→20; baseline
replay không sai khác ở frame nào. Đây là số ID hiển thị, chưa đo ID-switch
bằng ground truth. Mất mặt vẫn tăng epoch, xóa danh tính/quyền; ambiguity và
IoU không được nới. Lượt live cuối đổi cả bố trí nên không thể quy mọi cải
thiện cho tham số này.

Crop audit offline tìm scale lớn nhất không chứa mặt khác trong [2,0; 2,7],
giữ input 80×80 BGR float32, threshold và checkpoint. Trong 42 detection của
20 ảnh chỉ một detection đổi từ chặn crop thành passive LIVE; bộ sau không
cải thiện. **Không triển khai candidate crop**: thiếu mẫu tấn công đủ rõ và
chưa có bằng chứng an toàn. Xem `tools/audit_crowd_crops.py`.

## Regression và riêng tư

[706 kiểm thử đạt](evidence/crowd-huan-only-20261213-tests.txt), gồm ca giả lập
4 người thật + ảnh có nhãn riêng, mất bằng chứng giả mạo phải khóa lại, và
người lạ không kế thừa quyền sau phục hồi ID 400 ms. Upstream detector,
embedding, PAD và challenge trong bài giả lập được stub; không phải accuracy.

Camera đóng sạch, lỗi runtime bằng 0 và không có lệnh ở cả sáu lượt. Model,
ngưỡng, dữ liệu pilot/test cũ không đổi. Chỉ hai phiên được đồng ý mới lưu ảnh;
hai lần khởi tạo chẩn đoán lỗi trước đó lưu 0 ảnh và được giữ nguyên metadata.
PNG có quyền 0600, thư mục 0700, không upload. Không dùng ảnh để train/gallery.

Xóa riêng PNG chẩn đoán bằng:

```bash
.venv/bin/python -m tools.capture_crowd_diagnostic delete logs/private/crowd_diagnostic_20261213T051325142710Z
.venv/bin/python -m tools.capture_crowd_diagnostic delete logs/private/crowd_diagnostic_20261213T052230944327Z
```

Lệnh giữ metadata số liệu, không xóa các log gốc. Cần bố trí thật đủ mặt và
nguồn điện thoại rõ để tiếp tục kiểm chứng cảnh từ bốn người trở lên.
