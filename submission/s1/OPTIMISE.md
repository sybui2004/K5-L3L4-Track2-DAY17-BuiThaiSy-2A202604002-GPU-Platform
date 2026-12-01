# S1 · Tối ưu pipeline

Máy đo chạy Windows 11 với GPU GeForce RTX 3050 Laptop (4096 MiB) và PyTorch 2.11.0+cu128. Repo lưu một kết quả cho mỗi tag. Các tệp kết quả không ghi tổng số lần chạy, nguồn điện, chế độ điện hay ứng dụng đang mở. [Môi trường đo](../../results/env.json)

## Tổng hợp

Các thay đổi chồng lên nhau theo thứ tự từ trên xuống. Số lấy từ `results/s1/bench_<tag>.json`.

| Tag | Train img/s | Infer img/s | p95 ms/batch | Cold start s | loss_tail_mean | Commit |
|---|---:|---:|---:|---:|---:|---|
| baseline | 882 | 2370 | 5.10 | 0.1 | 1.924 | f96c34c |
| workers4 | 415 | 145 | 35.65 | 13.0 | 1.844 | 48e54e7 |
| workers4-persist | 443 | 3757 | 5.38 | 12.6 | 1.830 | acf3de4 |
| infer128 | 432 | 6738 | 13.33 | 12.9 | 1.862 | a8c2faf |
| train-batch64 | 575 | 6701 | 13.45 | 13.8 | 1.647 | 81a6e42 |
| train-workers0 | 1630 | 6831 | 13.24 | 12.7 | 1.665 | 550930b |

Agreement của cả 6 lượt: 1.000.

## baseline · profile trước khi sửa

Số từ profile: chờ dữ liệu 4.4 ms/step, chuyển + tính 18.2 ms/step (trung vị).

- Ở baseline, bước chuyển dữ liệu lên GPU và tính toán mất khoảng 4,2 lần thời gian chờ batch kế tiếp. Đây là phần chiếm nhiều thời gian hơn trong hai khoảng mà profiler đo. Muốn tách riêng thời gian truyền và thời gian chạy kernel cần xem trace chi tiết.
- Bằng chứng trong [profile baseline](../../results/s1/profile_baseline_summary.json) gồm `data_wait_ms` = 4.364 và `compute_ms` = 18.153.

## Tag `workers4`

- Lượt này thử giảm 4,4 ms chờ batch ở baseline bằng cách chuẩn bị ảnh song song.
- Mình đổi gì: `NUM_WORKERS` 0 → 4
- Số trước → sau (so với baseline): train 882 → 415 img/s · infer 2370 → 145 img/s · p95 5.10 → 35.65 ms · cold 0.1 → 13.0 s
- Chi phí dùng worker có vẻ lớn so với phần thời gian có thể tiết kiệm. Dấu hiệu rõ nhất là thời gian đến batch inference đầu tiên tăng gần 13 giây. Benchmark đo gộp khởi tạo iterator, chờ batch và chạy model nên chưa tách được chi phí riêng của từng worker.

## Tag `workers4-persist`

- Benchmark duyệt loader inference hai lần. Với bốn worker ở lượt trước, lần duyệt lấy throughput phải khởi động lại nhóm worker sau lượt làm nóng.
- Mình đổi gì: thêm `persistent_workers` cho cả train loader và infer loader
- Số trước → sau (so với workers4): train 415 → 443 img/s · infer 145 → 3757 img/s · p95 35.65 → 5.38 ms · cold 13.0 → 12.6 s
- Giữ worker sống cho phép lần duyệt thứ hai dùng lại nhóm đã khởi động. Vì vậy throughput của lần duyệt này tăng mạnh, trong khi batch đầu tiên vẫn phải chờ khởi động và cold start còn 12,6 s. Train chỉ chạy một epoch nên phép đo này ít tận dụng được việc dùng lại worker.

## Tag `infer128`

- Với batch 16, loader phải đưa 125 batch qua vòng lặp inference để xử lý 2.000 ảnh.
- Mình đổi gì: `INFER_BATCH` 16 → 128
- Số trước → sau (so với workers4-persist): infer 3757 → 6738 img/s · p95 5.38 → 13.33 ms · cold 12.6 → 12.9 s (train không đổi code: 443 → 432 img/s)
- Batch 128 giảm số lượt gọi model và đồng bộ GPU xuống 16. Mỗi lượt xử lý nhiều ảnh hơn và mất lâu hơn, nhưng tổng số ảnh xử lý mỗi giây tăng 79%.

## Tag `train-batch64`

- Một epoch ở batch 16 cần 625 bước forward, backward và cập nhật trọng số cho 10.000 ảnh.
- Mình đổi gì: `BATCH_SIZE` 16 → 64
- Số trước → sau (so với infer128): train 432 → 575 img/s · loss_tail_mean 1.862 → 1.647 (infer không đổi code: 6738 → 6701 img/s)
- Batch 64 giảm số bước mỗi epoch xuống 157, giúp phân bổ chi phí mỗi bước trên nhiều ảnh hơn. Throughput tăng khoảng 33% so với tag liền trước. Loss cuối epoch thấp hơn trong lượt đo này, còn chất lượng mô hình cần được đánh giá trên tập kiểm tra.

## Tag `train-workers0`

Loader train giảm từ 4 worker xuống 0, giữ batch 64. Loader inference vẫn dùng 4 worker và batch 128. Một epoch train trên 10.000 ảnh mất 6.14 s. Bản export S1 hiện dùng tag này. [Benchmark GPU](../../results/s1/bench_train-workers0.json) · [Bản export](../../results/s1.json)

## Thay đổi không giúp ích (bắt buộc ≥ 1)

- Tag: `workers4`
- Giả thuyết mà thay đổi này kiểm tra là bốn worker có thể chuẩn bị batch tiếp theo trong lúc GPU xử lý batch hiện tại. Kỳ vọng cá nhân trước lúc đo không được ghi lại.
- Khi tăng từ 0 lên 4 worker, throughput train giảm từ 882 xuống 415 img/s và throughput infer giảm từ 2370 xuống 145 img/s. Cold start tăng từ 0.1 lên 13.0 s.
- Hai lượt đối chứng giúp thu hẹp nguyên nhân. Giữ worker qua hai lần duyệt làm infer tăng từ 145 lên 3757 img/s. Ở batch train 64, bỏ riêng worker train làm train tăng từ 575 lên 1630 img/s. Cả hai phù hợp với giả thuyết rằng chi phí tạo worker và trao đổi batch ảnh hưởng đáng kể trên máy này. Chưa có phép đo tách riêng hai chi phí đó.

## Kết luận

- Tag đã export là `train-workers0`. Trong sáu lượt, tag này đạt cả throughput train cao nhất (1630 img/s) và throughput infer cao nhất (6831 img/s), với agreement 1.000.
- Nếu chỉ chọn một thay đổi từ cấu hình `train-batch64`, lựa chọn có bằng chứng trực tiếp là đặt loader train về 0 worker. Profile baseline gợi ý lợi ích tiềm năng của song song hóa khâu nạp dữ liệu khá nhỏ. Cặp benchmark `train-batch64` và `train-workers0` mới trực tiếp đo tác động của thay đổi này.
- Khi tăng batch infer từ 16 lên 128, throughput tăng từ 3757 lên 6738 img/s và p95 mỗi batch tăng từ 5,38 lên 13,33 ms. Với dịch vụ đã làm nóng và đủ lưu lượng để gom batch nhanh, có thể chọn batch tối đa 128. Muốn xác nhận SLO 200 ms cho mỗi yêu cầu, cần đo cả thời gian xếp hàng, gom batch và truyền dữ liệu. Với batch 128, benchmark chỉ có 16 batch nên lấy thời gian lớn nhất làm p95.
- Cold start là 0.1 s ở baseline và 12.6–13.8 s ở năm tag dùng worker inference. Đồng hồ bắt đầu sau khi đọc checkpoint vào RAM, tính thời gian dựng model, nạp trọng số vào model, chuẩn bị inference, tạo iterator, lấy batch đầu, chuyển batch lên GPU và chạy đến khi GPU đồng bộ. [Mã đo inference](../../lab/s1/bench.py)
