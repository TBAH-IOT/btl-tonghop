# Chẩn đoán ID điện thoại thay đổi — 12/12/2026

Preview canh khung `20261212T014050-733c8d66` chạy stage 1: phát hiện và tracking,
**không chạy nhận dạng, PAD hoặc xác thực TRUE**. Đây là lý do không thấy TRUE
trong preview; không thể dùng lượt này để kết luận xác thực mặt thật thất bại.
Chỉ lưu số liệu, không lưu ảnh/video. Cấu hình/model/ngưỡng không sửa.

## Bằng chứng từ toàn bộ 673 frame

30,047 giây, 22,398 FPS ở 640×480; camera đóng sạch, không lỗi, không command.
570 frame phát hiện một mặt; 103 frame phát hiện hai mặt; **0 frame có hai
mặt cùng GOOD**. Những số frame này tương quan, không phải accuracy/trial độc lập.

| Quan sát hiện tại | ID 1, mặt lớn | Các ID 2–10, mặt nhỏ |
|---|---:|---:|
| Số quan sát | 673 | 103 |
| GOOD | 644 | 1 |
| UNCERTAIN | 29 | 102 |
| Nguyên nhân chất lượng | FRAME_EDGE 29 | LOW_CONFIDENCE 102 |

ID 1 giữ liên tục epoch 0 trong cả phiên; kích thước bbox trung vị khoảng
169×227 px. Các track nhỏ có trung vị khoảng 68–83 px ngang, 89–101 px cao;
detector score trung vị từng track 0,819–0,865, dưới ngưỡng chất lượng 0,9.
Blur trung vị từng track nhỏ 343–910, không có reason BLUR: **không đủ bằng
chứng quy lỗi lần này cho blur hoặc chói**. LOW_CONFIDENCE là bằng chứng trực tiếp;
vai trò mặt thật/điện thoại dựa trên bố trí và tự báo cáo, không có pixel đối chứng.

## Vì sao ID nhỏ đổi

Tracker phục hồi ID hiển thị khi mất dấu tối đa 300 ms, IoU ít nhất 0,5;
giữ track mất tối đa 500 ms. Sau đó tạo ID mới, không đoán danh tính để nối.
Replay cùng detector output tái lập chính xác toàn bộ track của 673 frame.

- ID 6 → 7: mất 487 ms, IoU 0,682; vượt cửa sổ phục hồi 300 ms.
- ID 7 → 8: mất 356 ms, IoU 0,949; vẫn vượt cửa sổ phục hồi.
- ID 8 → 9: mất 390 ms, IoU 0,947.
- ID 9 → 10: mất 902 ms, vượt cả thời gian giữ track.
- Các lần khác có khoảng mất nhiều giây hoặc IoU thấp; không phải lỗi đổi
  thứ tự danh sách detection đơn thuần.

Đây là mất/phân mảnh detection của mặt nhỏ. Chưa thể kết luận ID-switch giữa
hai người vì chưa có định danh ground truth theo từng bbox.

## Ablation offline: chỉ thay cửa sổ phục hồi hiển thị

Giữ cùng 673 detector output, IoU, retention, quality và tất cả yếu tố khác.
Không chạy lại model hoặc dùng vai trò mặt thật/điện thoại làm đầu vào tracker.

| Phục hồi tối đa | Số ID hiển thị toàn phiên | Số cặp ID/epoch nhìn thấy |
|---|---:|---:|
| 300 ms, baseline vận hành | 10 | 28 |
| 450 ms, chỉ offline | 8 | 28 |
| 500 ms, chỉ offline | 7 | 28 |

Tăng cửa sổ giảm phân mảnh ID hiển thị, **không làm tăng số mặt GOOD hoặc khôi
phục liên tục xác thực**. Chưa có replay PAD/auth, dữ liệu người đi chéo nhau
hoặc người thay vị trí để đánh giá rủi ro nối nhầm. Vì vậy chưa áp dụng biến thể
vào cấu hình vận hành, chưa báo giảm false reject/false accept từ ablation này.
Mọi mất dấu vẫn phải tăng epoch và hủy bằng chứng xác thực cũ.

## Preview canh lại và ảnh màn hình người dùng gửi

Lượt `20261212T014648-0a6ceecc` sau khi người dùng xác nhận bố trí lại có 629
frame / 30,010 giây, 20,960 FPS. Có 481 frame một mặt, 148 frame hai mặt;
vẫn không có frame nào hai mặt cùng GOOD. ID 1 giữ đủ 629 frame; ID hiển thị
toàn phiên từ 1 đến 17. Cả 148 quan sát mặt nhỏ đều LOW_CONFIDENCE, score trung
vị 0,837. Không có thay đổi runtime giữa hai preview; không so hai bố trí như
ablation thuật toán hoặc coi số ID tăng là bằng chứng model suy giảm.

Ảnh màn hình người dùng gửi sau phiên cho thấy mặt trên điện thoại sáng
trắng, thiếu chi tiết; dòng LOW_CONFIDENCE/TRACK_RECOVERED/TRACK_MISSING
phù hợp với log mất dấu. Đây là quan sát trực quan, chưa đo độ phơi sáng và
không chứng minh nguyên nhân duy nhất. Không lấy ảnh đã có overlay để chạy
lại PAD rồi coi là kết quả camera gốc. Chưa lưu thêm bất kỳ ảnh webcam nào.

## Cách đo tiếp

Cập nhật lượt sau: phiên `20261212T055143-8901df0c` không mở được camera, thu
0 frame. Kiểm tra thấy OBS giữ `/dev/video0`; không tự dừng tiến trình. Sau
khi người dùng xác nhận đóng OBS, phiên `20261212T055325-70eeee50` mở được
camera và hoàn tất 695 frame: 334 frame một mặt, 361 frame hai mặt, vẫn 0 frame
hai mặt cùng GOOD. Cả hai lượt và log lỗi đều giữ nguyên.

Mặt nhỏ có bbox trung vị 18,28×23,36 px; 360/361 quan sát SMALL_FACE, 242/361
LOW_CONFIDENCE (các reason có thể đồng thời, không cộng làm mẫu số). Người
dùng xác nhận khung nhỏ bám đúng mặt trên điện thoại; đây là tự báo cáo, không
có bản ghi pixel để kiểm tra độc lập. Bước chỉnh nguồn cụ thể là phóng mặt
trong ảnh khoảng ba lần so với bố trí này, còn đủ trán/cằm. Vượt min 48 px
chưa bảo đảm GOOD, PAD hợp lệ hoặc TRUE. Không hạ min_face_size để bù nguồn nhỏ.
[Số liệu và hash hai lượt tiếp](evidence/crowd-framing-20261212-followup.json).

Lượt phóng ảnh tiếp theo đã có 550/667 frame hai mặt cùng GOOD; lượt auth hai
mặt sau đó giữ ổn định ID 1/2 nhưng bị chặn do crop và trùng danh tính.
[Báo cáo riêng và mẫu số từng track](crowd-mixed-20261212.md). Điều này không
thay kết quả của các preview kém chất lượng bên trên hoặc chứng minh ca mixed
đã đạt yêu cầu xác thực.

1. Giảm độ sáng điện thoại đến khi còn rõ mắt, mũi, miệng thay vì vùng trắng;
   phóng ảnh toàn màn hình, giữ điện thoại cố định cùng tầm với mặt thật, ảnh
   còn trọn, tránh phản sáng. Điều chỉnh nguồn ảnh trước khi thay ngưỡng.
2. Giữ đầu ở giữa hình, chừa khoảng trống trên/quanh đầu. Mặt quá lớn hoặc sát
   biên có thể thiếu context PAD dù detection GOOD; GOOD chưa đồng nghĩa crop hợp lệ.
3. Canh khung trước để hai mặt có detection ổn định và chất lượng đạt. Không
   kỳ vọng TRUE trong stage 1. Sau đó mới khai bố trí và đo stage 4 ở session mới.
4. Khi cả hai track claim cùng danh tính, policy hiện khóa trùng danh tính;
   chưa cho phép TRUE mặt thật đồng thời SPOOF ảnh trong mọi trường hợp. Cần
   kiểm chứng riêng trước khi thay quy tắc, không chọn track lớn nhất để cấp quyền.

Phiên trước có TRUE trên mặt thật đơn lẻ; điều đó không bảo đảm TRUE trong
ca hai mặt còn thiếu dữ liệu. Chưa nghiệm thu outsider FALSE, nhiều người thật,
đổi chỗ/cắt nhau hoặc quyền sở hữu cử chỉ.

[Số liệu, hash và từng lần tạo ID](evidence/crowd-framing-20261212-summary.json).
[41 regression PASS](evidence/crowd-framing-20261212-tests.txt) kiểm tracker,
verdict, crowd pipeline và deadline; toàn bộ regression gần nhất 676 PASS.
Không có runtime thay đổi trong đợt chẩn đoán này. Snapshot script replay riêng
tư tại `reports/crowd_self_clockfix_20261212_v1/audit_framing_snapshot.py`, chạy
từ gốc repo bằng `PYTHONPATH=. .venv/bin/python` và đường dẫn script; dữ liệu
gốc JSON/JSONL vẫn giữ nguyên. Không gộp preview hoặc phiên hai mặt vào PAD 80 lượt.
