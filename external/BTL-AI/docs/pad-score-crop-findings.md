# PAD Score & Crop Audit — phân tích 143 frame đã ghi

Trial `T01_P01_001`, run `pad_pilot_20261104T051328_61b1ed77`: dùng lại đủ143
frame theo đúng thứ tự, không chạy lại model, không dựng lại pixel hoặc sửa
nhãn/kết quả. Cả143 frame có score, gồm40 LIVE/27 SPOOF/76 UNKNOWN. Đây là
một lượt của P01; không là143 phép thử độc lập hoặc kết quả accuracy chính thức.

## Đồ thị theo thời gian

![live_score theo clock đã ghi, đánh dấu21/71/139](evidence/pad-score-crop-time.png)

Trục thời gian dùng monotonic post-inference timestamp đã ghi, trừ timestamp
quyết định đầu tiên; không suy từ frame/FPS hoặc tự coi đó là trial-start time.
Khoảng quan sát7.966 giây. Đánh dấu frame21 (first raw SPOOF/veto đơn lẻ),
71 (first raw LIVE),139 (first raw negative đủ3 frame/250 ms). Nhãn Temporal
gốc vẫn UNKNOWN cả lượt; đường score không thay thế quyết định fail-closed.

## Tương quan và kiểm tra xu hướng thời gian

Pearson/Spearman đo mối liên hệ giữa score với bbox gốc, effective crop scale,
kích thước mặt và blur. Level dùng143 cặp; sai phân dùng142 cặp frame liền
kề cùng track/epoch, không nối qua khoảng mất quan sát lớn. Không tính p-value
giả định các frame độc lập và không suy quan hệ nhân quả.

| Feature | Pearson level | Spearman level | Pearson sai phân | Spearman sai phân |
|---|---:|---:|---:|---:|
| Diện tích bbox | 0.9085 | 0.8190 | 0.0530 | 0.1424 |
| Chiều cao bbox | 0.8987 | 0.7626 | 0.0339 | 0.0913 |
| Effective crop scale nhỏ nhất | -0.8992 | -0.7647 | -0.0392 | -0.0918 |
| Blur, Laplacian variance | -0.7221 | -0.7373 | -0.1721 | -0.1076 |
| Confidence detector | -0.6375 | -0.5717 | 0.0183 | 0.0189 |

Tương quan mạnh ở mức level giảm nhiều khi xét thay đổi liên tiếp. Xu hướng
chung theo thời gian hoặc yếu tố chưa quan sát có thể chi phối. Sai phân cũng
không loại được mọi phụ thuộc thời gian; **chưa chứng minh crop hoặc blur gây
score đổi nhãn**. Không chọn/nới threshold từ các hệ số này.

Các feature không độc lập: mặt lớn hơn làm effective crop scale nhỏ đi khi
chiều cao crop bị giới hạn. Chiều cao effective crop **480 px không đổi**, nên
correlation với nó là **N/A/null**, không phải0. Diện tích bbox chính là ước
lượng số pixel bbox mặt gốc, không phải diện tích mặt đã segmentation.

Theo hình học bbox/crop, mặt chiếm khoảng33.50–38.74 px chiều rộng và
33.57–38.74 px chiều cao trong input80×80. Đây chỉ là **ước lượng occupancy**,
không xác minh được pixel thật, phản xạ, độ sáng hoặc nội dung tensor của
lượt cũ. Không tạo hình ảnh80×80 giả từ những con số này.

[JSON đầy đủ22 feature và provenance](evidence/pad-score-crop-summary.json),
[bảng số theo143 frame](evidence/pad-score-crop-numeric.csv). Bốn SHA256 input
trước/sau khớp. Checkpoint, preprocessing, cấu hình và quyết định không đổi.

## Regression và công việc tiếp theo

[11/11 test phân tích PASS](evidence/pad-score-crop-correlation-tests.txt):
ranking có ties, constant/null, thiếu dữ liệu, sự gián đoạn/gap/epoch, hình học
half-open, input bất biến và output private mới. Đây là regression phần mềm.

Để kiểm tra trực quan cần crop tensor thực từ một phiên mới do người thử
chủ động bật consent, có dữ liệu/version riêng. Thử60/80/100 cm giữ các điều
kiện khác cố định và báo cáo cả UNKNOWN/ERROR, không dùng để công bố accuracy
chính thức. [Hướng dẫn audit và lưu/xóa crop](pad_score_crop_audit.md).
