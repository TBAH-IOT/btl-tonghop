# Giai đoạn 1–2 — chẩn đoán và chặn bằng chứng lặp

Nguồn numeric: [diagnosis](evidence/team-observation-diagnosis.json).
Tách NO_FACE, quality subreason, context, multi-face và raw score; thiếu pixel/
annotation nên không đo recall, glare, đổi người thật, NMS bỏ sót hoặc jitter
landmark. Quality thấp không tự chứng minh model PAD chấm nhầm SPOOF.

Sửa thực: FacePipeline trước đây không kiểm frame ID/timestamp, stage2 có thể
cộng stable_frames khi gọi lại một Frame. Đã chặn trước detector, xóa identity/
challenge khi lỗi; watermark không lùi. Gap >= tracker retention bỏ chuỗi
identity cũ; tracker tiếp tục giữ semantics epoch/reacquire sẵn có. Không dùng
vị trí dự đoán để tạo danh tính/PAD. Không đổi YuNet/crop/threshold, không EMA
bbox vì thiếu dữ liệu đo jitter. Mirror chỉ áp dụng trong UI; SFace nhận box và
5 landmark cùng detection trên ảnh gốc; PAD crop ảnh gốc độc lập SFace.

Log realtime thêm actual_image_size, detector_ran, bbox, landmarks, score,
quality subreason/blur, effective crop và scale; từng track có ID/epoch và
identity/liveness như trước. Chẩn đoán bằng:

```bash
.venv/bin/python -m tools.diagnose_observations reports/pad_distance_audit_1/frame_predictions.csv
```

[Regression](evidence/team-observation-tests.txt) gồm test thật pipeline với
fixture EXAMPLE_ONLY: duplicate không gọi encoder, equal timestamp bị từ chối,
gap mất confirmation; identity/liveness/session/auth cũ tiếp tục đạt.
Chưa có camera/box annotation nên chưa tuyên bố tăng recall/FPS hoặc giảm
challenge reset thực tế. Không chạy multiscale/crop variant cùng thay đổi này.
