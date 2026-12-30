# Offline: xác nhận negative qua nhiều frame và kiểm tra rủi ro LIVE sớm

Tiếp theo [phân tích đủ 143 frame](pad-veto-step1.md), thử các phương án trên
**cùng score, cùng timestamp, cùng bbox/quality/track input**. Không gọi model,
không mở camera, không sửa nhãn hoặc bất kỳ trial/frame CSV gốc nào. Giữ
MiniFASNetV2, LIVE≥0.9/SPOOF≤0.2, positive 3 frame/250 ms, window1 giây, gap500 ms.
Tập143 frame là một trial; pilot cũ 22 attempt và exploratory replay được báo
cáo riêng, không gộp mẫu số hoặc biến frame thành trial độc lập.

## 1. Phương án và nguyên tắc an toàn

| Phương án | Khác biệt duy nhất cần kiểm tra |
|---|---|
| temporal_v2 | Policy đang ghi nhận: trusted SPOOF bất kỳ đặt veto cả trial |
| latch_off_control | Chỉ tắt final_negative_latch, mọi gate/veto giữ nguyên |
| confirm_probe | Veto trusted SPOOF sau ≥3 frame liên tiếp và ≥250 ms; thử bỏ chặn negative chưa xác nhận, **chỉ offline để đo rủi ro** |
| confirm_guarded | Như confirmation probe, nhưng negative chưa giải quyết vẫn chặn LIVE/giữ UNKNOWN |

Chuỗi xác nhận negative dùng chính tham số3/250 đã có, không chọn lại bằng GT.
Gray/unscored/NO_FACE/epoch/gap phá chuỗi confirmation. Negative đã xác nhận
không bị majority LIVE hoặc timeout quên đi; current LIVE vẫn phải qua gate và
ổn định. Raw negative stale/ambiguous vẫn veto-only theo ranh giới bảo thủ cũ.
Guarded không tự coi nhiều LIVE sau đó là bằng chứng giải quyết negative; cần
reset trial hoặc một nguồn bằng chứng khác đã được validation.

Module `confirmed_temporal.py` tách riêng và **không được chọn bởi live runner**.
Policy cũ chỉ thêm hook nội bộ với hành vi mặc định giữ nguyên; regression xác
nhận lịch sử cũ không đổi. Probe không được đưa vào YAML hoặc mở quyền thực tế.

## 2. Kết quả trên trial đang lỗi

[JSON đầy đủ](evidence/pad-veto-step2-comparison.json),
[trial comparison](evidence/pad-veto-step2-trials.csv),
[572 prefix của143 frame ×4 phương án](evidence/pad-veto-step2-target-prefixes.csv).

| Phương án | First veto frame | First LIVE frame | LIVE prefix | Final / sticky acceptance |
|---|---:|---:|---:|---|
| temporal_v2 | 21 | Không | 0 | UNKNOWN / false |
| latch_off_control | 21 | Không | 0 | UNKNOWN / false |
| confirm_probe | 139 | **76** | **37** | UNKNOWN / **true** |
| confirm_guarded | 139 | Không | 0 | UNKNOWN / false |

![Probe nhận LIVE trước khi negative muộn được xác nhận](evidence/pad-veto-step2-probe.png)

Tắt latch không thay đổi143 prefix của trial này: nguyên nhân đầu tiên là
veto đơn lẻ, không phải latch. Với probe, current raw LIVE ổn định cho phép
LIVE ở frame 76, khoảng4.258 giây từ valid face đầu, chỉ289 ms từ raw LIVE
đầu. Negative ở frame 21 vẫn chưa được giải quyết. Sau đó chuỗi SPOOF134–140
đủ thời gian tại frame 139; final lại UNKNOWN vì có cả hai loại bằng chứng.

**Loại probe khỏi triển khai.** Nhìn riêng final sẽ bỏ sót 37 lần LIVE trong
khi nghi ngờ còn tồn tại. Trial thật được xác nhận LIVE nên không gọi nó là
attack bị lọt; đây là vi phạm quy tắc không tự chấp nhận khi negative chưa
giải quyết. Một sequence tấn công tổng hợp EXAMPLE_ONLY có isolated SPOOF rồi
LIVE rồi SPOOF ổn định cũng tái hiện old attack accept0→probe1. Không đổi GT
của trial thật để tạo minh chứng này.

Guarded giữ UNKNOWN, spoof_veto chỉ đặt sau confirmation, nhưng không làm
đẹp genuine acceptance. BPNRR của run mới vẫn1/1=100% với cả bốn phương án;
APCER/BPCER binary N/A vì không có trial binary/attack. Không diễn giải một
trial là ước lượng tổng quát.

## 3. So sánh pilot cũ và video phát lại

Pilot cũ 22 attempt, bao gồm hai ERROR và hai retry; same-input replay với
historical acquisition clock/finish proxy, không có bbox/epoch của CSV cũ:

| Phương án | LIVE/SPOOF/UNKNOWN/ERROR | Non-response | APNRR | BPNRR | Genuine denial | Attack accept |
|---|---|---|---|---|---|---|
| temporal_v2 | 3/10/7/2 | 9/22 | 6/16=37.5% | 3/6=50% | 3/6=50% | 0/16 |
| latch_off_control | 3/5/12/2 | 14/22 | 11/16=68.75% | 3/6=50% | 3/6=50% | 0/16 |
| confirm_probe | 3/10/7/2 | 9/22 | 6/16=37.5% | 3/6=50% | 3/6=50% | 0/16 |
| confirm_guarded | 3/10/7/2 | 9/22 | 6/16=37.5% | 3/6=50% | 3/6=50% | 0/16 |

APCER PRINT/PHONE/REPLAY của temporal_v2/probe/guarded:0/2,0/4,0/4; BPCER0/3.
Latch-off chỉ còn0/1,0/3,0/1 binary. Planned-only20 lưu riêng trong JSON:
temporal/probe/guarded12 binary / 8 non-response, APNRR6/15=40%, BPNRR2/5=40%;
latch-off7 binary / 13 non-response và không còn replay binary nên APCER_REPLAY,
ACER liên quan N/A. Các tỷ lệ outcome lấy trực tiếp các count/mẫu số trong JSON;
giữ nguyên hai ERROR, không bỏ trial hoặc đổi UNKNOWN thành SPOOF cho metric.

Không có attack raw LIVE trong pilot 16 attack attempt nên tập này không phân
biệt được rủi ro hồi phục sau isolated negative. Chưa có căn cứ nói probe an
toàn chỉ vì nó không tăng attack accept trên tập nhỏ này.

Đã đọc lại **toàn bộ 1146 face_frame event** của exploratory replay
`20261103T180952-9f7819f4`, không chỉ trích105 score tốt:932 NO_FACE,110 UNKNOWN,
104 raw LIVE. Ground-truth category dựa vào `test_case=replay_video` đã ghi
trong companion JSON; không suy từ tên file hoặc dự đoán. Track/epoch có log,
nhưng clock chỉ arrival proxy; score nguồn chịu identity gate cũ, không có
bằng chứng PLAY độc lập cho toàn phiên. Không trộn vào metric trial 8 giây.

**Cả bốn engine offline đều từng nhận LIVE** trên chuỗi passive đó, lần đầu
384 ms từ valid scored face đầu. Đây là counterfactual của classifier thụ
động, không phải hệ thống active challenge/cấp quyền gốc đã phát LIVE. Điểm
yếu 104 raw LIVE replay chưa được sửa: khi model trả LIVE kéo dài và không có
negative, Temporal đơn thuần không tự biết đó là video giả. Chưa thay model,
checkpoint hoặc nới ngưỡng để che điểm yếu này.

## 4. Latency, chất lượng và kết luận

Latency chấp nhận đo từ arrival của **valid face đầu tiên** đến causal current
LIVE; thêm thời gian từ raw LIVE đầu để tách thời gian quan sát và stability.
Với old/guarded ở trial 143, latency accept là **N/A/censored**, không phải0 ms
hoặc8.04 giây. Trial8.040122 giây là cửa sổ đo, không phải thời gian xác nhận.
Probe4.258 giây là lần chấp nhận bị cấm; không phải thành tích latency.

Đo webcam gốc143 mẫu: FPS17.786; PAD p95 3.745 ms, pipeline p95 32.208 ms,
decision p95 0.500 ms. Offline update p95 khoảng 0.012–0.020 ms mỗi phương án
trong snapshot2 chỉ quanh engine call, không có model/camera/diagnostic JSON/
UI/I/O; không dùng nó để khẳng định pipeline nhanh hơn. Chưa tối ưu độ trễ
hoặc giảm stability khi phân loại còn mâu thuẫn.

143/143 score đã hợp lệ nên không hạ quality gate; pixel80×80 không được lưu,
chưa đánh giá trực quan crop. Đề xuất thu validation có kiểm soát crop/context
và ánh sáng từng yếu tố, hoặc đối chiếu bằng một nguồn liveness độc lập đã
validation. Không tự coi quay đầu/chuyển động là giải quyết mâu thuẫn PAD.

[54/54 kiểm thử tập trung PASS](evidence/pad-veto-step2-tests.txt): 26 Temporal
cũ,13 confirmation,8 ablation và7 diagnosis. Có regression143 prefix, pending
negative không bị majority/gap/đổi epoch quên đi, reliable negative veto, late
negative không xóa sticky accept, synthetic attack probe, GT không đi vào
engine, giữ ERROR/N/A/input hash và output private mới. Số test phần mềm không
được cộng vào số trial PAD. Chưa có phương án đủ bằng chứng giảm BPNRR an toàn;
không triển khai probe hoặc tự thay đổi kết quả pilot.
