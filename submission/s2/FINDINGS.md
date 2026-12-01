# S2 · Findings

Dự đoán: [predictions.yaml](predictions.yaml) · Kết quả: [matrix](../../results/s2/matrix.json) · [scaling](../../results/s2/scale_w1_processes.json) · [shard](../../results/s2/shard.json) · [policy cpu](../../results/s2/autoscale_cpu_sim.json) · [policy queue](../../results/s2/autoscale_queue_sim.json)

## 1. Dự đoán so với số đo (n = 8)

| Việc | Cách chạy | Dự đoán | Đo được | Thời gian |
|---|---|---:|---:|---:|
| W1 | sequential | 1.00× | 1.00× | 3.01 s |
| W1 | threads | 0.95× | 1.14× | 2.63 s |
| W1 | processes | 3.0× | 1.98× | 1.52 s |
| W1 | async | 1.0× | 1.23× | 2.45 s |
| W2 | sequential | 1.00× | 1.00× | 1.67 s |
| W2 | threads | 4.0× | 4.50× | 0.37 s |
| W2 | processes | 3.0× | 2.18× | 0.76 s |
| W2 | async | 1.0× | 0.93× | 1.79 s |
| W3 | sequential | 1.00× | 1.00× | 6.87 s |
| W3 | threads | 6.0× | 8.46× | 0.81 s |
| W3 | processes | 2.5× | 5.67× | 1.21 s |
| W3 | async | 7.0× | 7.37× | 0.93 s |

Ghi chú đo: ở lần chạy matrix đầu (khi processes/async còn lỗi), W1 sequential mất 2.13 s; lần này 3.01 s.

### Các ô đoán sai

- **W3 processes (đoán 2.5×, đo 5.67×):** Có 96 lần gọi socket, mỗi lần chờ khoảng 60 ms. Tám process có thể chồng nhiều khoảng chờ, nên chi phí khởi động được chia cho đủ nhiều việc. Kết quả 1,21 s cho thấy dự đoán đã đánh giá quá cao ảnh hưởng của spawn.
- **W1 processes (đoán 3.0×, đo 1.98×):** Chỉ có 16 phép tính cho 8 process. Thời gian tạo pool, phân phối task và thu kết quả đều nằm trong 1,52 s. Chia đôi thời gian đã là có lợi, nhưng mỗi process chỉ nhận khoảng hai task để bù phần chi phí chung.
- **W1 threads / async > 1× dù có GIL:** Cả hai tỷ số đều lấy 3,01 s của lượt tuần tự làm tử số. GIL giới hạn vòng lặp Python của threads, còn coroutine W1 chạy trọn phép tính trước khi nhường quyền. Dao động của mốc tuần tự có thể đẩy cả hai tỷ số lên. Cần đo lặp xen kẽ để biết mức chênh nào tái lập được. 
- **W2 processes thấp hơn threads:** Mỗi lần băm khối 1 MiB, `hashlib` nhả GIL. Threads vừa tận dụng được nhiều lõi vừa dùng chung bộ nhớ. Processes cũng tăng tốc nhưng mất thêm chi phí khởi động và trao đổi task. Async W2 đạt 0,93× vì phép băm đồng bộ giữ luồng sự kiện đến khi xong.

## 2. Amdahl · W1 processes

| n | Thời gian | S(n) | Hiệu suất S(n)/n | s tính từ điểm này |
|---:|---:|---:|---:|---:|
| 1 | 2.86 s | 1.00 | 100% | – |
| 2 | 1.93 s | 1.48 | 74% | 0.35 |
| 4 | 1.38 s | 2.07 | 52% | 0.31 |
| 8 | 1.31 s | 2.19 | 27% | 0.38 |

Fit bình phương tối thiểu `S(n) = 1 / (s + (1−s)/n)`: **s ≈ 0.36**, giới hạn speed-up 1/s ≈ 2.8×.

Hệ số 0,36 là phần tuần tự **hiệu dụng** của thí nghiệm có kích thước cố định. Nó gộp phần điều phối pool và các chi phí tăng theo số process. Phép đo chưa tách được từng nguyên nhân. Tăng từ 4 lên 8 process chỉ rút ngắn từ 1,384 xuống 1,308 s, khoảng 5,5%. Với tải tương tự, 4 process là điểm thử hợp lý khi máy còn phục vụ việc khác.

## 3. Shard

Sau khi sửa: 6000/6000 kiện xử lý đúng một lần, 0 trùng, 0 mất, imbalance 1.02× (1535 / 1474 / 1464 / 1527).
Trước khi sửa: 832 đúng một lần, 4596 trùng, 572 mất, imbalance 2.25×.

Mỗi worker dùng `spawn` nhận toàn bộ danh sách rồi tự chọn kiện theo rank. Hash chuỗi tích hợp có thể khác nhau giữa các trình Python, khiến hai worker cùng nhận hoặc cùng bỏ một kiện. Mã mới dùng CRC32 trên toàn bộ ID kho–tuyến–số thứ tự. Các worker vì thế thống nhất rank, còn kiện của kho lớn được rải sang nhiều rank. Đổi lại, thao tác gom kết quả theo kho phải đọc nhiều shard. [Mã chia shard](../../lab/s2/shard.py)

## 4. Policy A (cpu) so với B (queue)

Seed 1444, cold start 12.69 s (từ S1).

| Chỉ số | cpu | queue |
|---|---:|---:|
| p95 thời gian chờ | 206 s | 12 s |
| Tỉ lệ vi phạm SLO 2 s | 96.6% | 74.3% |
| worker-seconds | 291 | 720 |
| Tổng giây trễ | 237 617 | 8 828 |
| Cost | 47 814 | 2 486 |
| Số lần đổi số worker | 0 | 9 |

Self-check trên seed công khai (cost queue / cost tham chiếu): ×0.91, ×0.90, ×1.03, ×0.93, ×0.78, ×0.91.

Trong replay, worker bận hết công suất I/O chỉ dùng khoảng 15% CPU, thấp hơn mục tiêu 60%. Policy CPU vì thế giữ một worker dù hàng đợi tăng. Policy queue ước lượng số worker bổ sung bằng số việc chờ chia cho lượng việc một worker xử lý trong 5 s, làm tròn lên. Controller trừ số worker đã khởi động hoặc đang chờ sẵn sàng khi quyết định cấp thêm. Lịch sử đề xuất trì hoãn giảm tải khoảng một cold start.

Cả hai phục vụ 2.309 việc. Queue dùng thêm 429 worker-giây nhưng giảm 228.789 giây trễ cộng dồn. Theo công thức `worker_seconds + 0,2 × late_task_seconds`, chi phí giảm khoảng 94,8%. Ở giây 60, queue đã về một worker ngay trước đợt tăng tải kế tiếp. p95 chờ vẫn là 12 s so với SLO 2 s. Một phép thử tiếp theo là giữ worker lâu hơn và đo số giây trễ tiết kiệm trên mỗi worker-giây phát sinh.
