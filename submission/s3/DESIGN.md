# LogiX-VN · phân loại ảnh kiện hàng ở 100 trạm

Số máy kiểm: [design.yaml](design.yaml) · Manifest: [parcel-api](manifests/parcel-api.yaml) · [parcel-api-hpa](manifests/parcel-api-hpa.yaml) · [parcel-classifier](manifests/parcel-classifier.yaml)

## 1. Ứng dụng và tải

| Giả định | Giá trị |
|---|---|
| λ peak | 1000 ảnh/s (100 trạm × 10 ảnh/s) |
| Peak / trung bình | 4 (trung bình 250 ảnh/s) |
| SLO p95 | 200 ms, từ cổng nhận ảnh đến khi trả nhãn |

Mỗi camera gửi ảnh kèm ID trạm và ID khung hình. API kiểm tra ID, chuyển ảnh cho classifier, rồi trả nhãn để bộ phân luồng chọn làn. Mốc 10 ảnh/s tương ứng một khung hình mỗi 100 ms lúc cao điểm. Ngân sách phản hồi 200 ms và tỷ lệ đỉnh/trung bình là giả định vận hành cần xác nhận tại trạm. Nếu cả 100 trạm lên 30 ảnh/s, cùng công thức sizing sẽ cần 15 pod API và 3 GPU.

## 2. Nút thắt

| Bằng chứng | Số |
|---|---|
| S1 · X GPU (batch 128) | 6831 img/s |
| S1 · X GPU baseline (batch 16) | 2370 img/s |
| S1 · cold start | 12.69 s |
| S2 · p95 chờ, policy queue / cpu | 12 s / 206 s |
| S2 · Amdahl W1 processes | s ≈ 0.36 |

API chủ yếu chờ dữ liệu ảnh và kết quả từ classifier. Phép thử W3 cho thấy có thể chồng thời gian chờ socket bằng threads hoặc async. Nếu bổ sung tiền xử lý Python nặng như W1, cần đo riêng CPU vì tăng từ 4 lên 8 process chỉ tiết kiệm khoảng 76 ms trong phép thử đó. Tầng ResNet-18 dùng GPU. Ở batch 16 và mục tiêu sử dụng 70%, thiết kế dành cho mỗi GPU 1.400 ảnh/s, trong khi 5 API chỉ có tổng 1.050 request/s ở cùng mức sử dụng. Theo giả định này, API sẽ chạm ngưỡng tăng tải trước. [Benchmark GPU](../../results/s1/bench_baseline.json) · [Kết quả S2](../../results/s2.json)

## 3. Sizing

| Tầng | λ·share | X | ρ | replicas = ⌈λ/(X·ρ)⌉ | W | L = λW | cold start | λ·T_cold |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| parcel-api | 1000 | 300 | 0.70 | 5 | 0.020 s | 20 | 2 s | 2000 |
| parcel-classifier | 1000 | 2000 | 0.70 | 1 | 0.025 s | 25 | 12.69 s | 12 693 |

Mỗi request mang một ảnh và đi qua cả hai tầng. Công suất API 300 request/s/pod là giả định. Với GPU, chọn 2.000 ảnh/s để chừa biên so với 2.370 ảnh/s đo ở batch 16. Batch tối đa 16 và thời gian chờ gom tối đa 15 ms phù hợp hơn với ngân sách phản hồi so với việc chờ đủ 128 ảnh ở tải thấp. Các giá trị W là trung bình giả định cho định luật Little. SLO p95 cần đo đầu cuối, kể cả thời gian xếp hàng.

Nếu GPU duy nhất ngừng phục vụ ở tải đỉnh, khoảng 12.693 ảnh có thể đến trong 12,69 s khởi động. Lưu ảnh giúp kiểm tra lại, nhưng mỗi kiện hết hạn phải được chuyển sang làn thủ công ngay. Cold start lấy từ S1 là ước lượng ban đầu cho Triton và chưa bao gồm lịch cấp node hay tải image.

## 4. Kiến trúc

```mermaid
flowchart LR
  cam[Camera trạm] --> api[parcel-api · Deployment] --> clf[parcel-classifier · InferenceService · GPU]
```

API có ít nhất hai pod để có thể bảo trì luân phiên. HPA dùng số request đang xử lý ở tầng API. Gauge cần đo đúng khoảng 20 ms tính cho tầng này; nếu tính cả thời gian chờ GPU, phải hiệu chuẩn lại mục tiêu. Triton gom batch ở hàng đợi trước model. Độ sâu hàng đợi và tuổi ảnh cũ nhất là tín hiệu theo dõi khả năng phục vụ. Manifest hiện giữ cố định một GPU nên chưa tự tăng replica theo độ sâu hàng đợi.

## 5. GPU

Thiết kế dành riêng một GPU có công suất tương đương RTX 3050 Laptop đã đo cho classifier. Một nhóm vận hành giữ quota một GPU cho inference; job huấn luyện cần tài nguyên khác hoặc khung giờ bảo trì. Với quota này, time-slicing hay MPS cho job thứ hai sẽ làm độ trễ phụ thuộc tải đồng thời. Chưa cần một hàng đợi Kueue cho nhiều nhóm. Khi GPU duy nhất hỏng, hệ thống chấp nhận chuyển làn thủ công trong lúc phục hồi.

## 6. Manifest

Deployment và Service `parcel-api` nhận ảnh và chuyển yêu cầu đến endpoint inference. HPA đặt 2–5 pod, mục tiêu trung bình 4 request đang xử lý/pod, từ 20 request đồng thời chia 5 pod ở đỉnh. API phải xuất gauge `parcel_api_in_flight_requests` qua custom metrics adapter. InferenceService cấp một GPU nguyên cho Triton và mount PVC `parcel-models` ở `/models`. Readiness gọi `/v2/models/parcel-classifier/ready`; cấu hình model trong PVC cần khai báo warmup để chỉ nhận ảnh sau lượt chạy thử. Các manifest đã qua checker S3; kiểm thử trên cluster cần image API, model và metric adapter.

## 7. Khi nó hỏng

| Tình huống | Phát hiện | Phản ứng |
|---|---|---|
| Camera gửi lại cùng ảnh sau khi hết hạn | Đếm số ID trạm–khung hình lặp sau timeout. | Tra lại nhãn theo ID và chỉ phát lệnh phân luồng một lần. |
| GPU khởi động lại khi băng chuyền vẫn gửi ảnh | Replica ready về 0 hoặc tuổi ảnh chờ sắp vượt 200 ms. | Chuyển kiện quá hạn sang làn thủ công, lưu ảnh để đối soát và bỏ lệnh đến muộn. |
| Camera lệch góc / bẩn ống kính | Tỷ lệ nhãn dưới ngưỡng tin cậy tăng cục bộ ở một camera; kiểm tra ảnh mẫu. | Tách luồng lỗi sang kiểm tra thủ công và hiệu chỉnh camera trước khi đưa trạm trở lại. |

## 8. Chi phí và phương án rẻ hơn

| Chỉ số | Giá trị |
|---|---|
| Giá GPU-giờ (giả định) | 0.25 USD |
| GPU-giờ/ngày tối thiểu / peak | 24 / 24 |
| USD / 1000 request | 0.000278 |

Giữ một GPU cả ngày tốn 6 USD theo đơn giá giả định. Với trung bình 250 request/s, hệ thống nhận 21,6 triệu request/ngày, tương ứng 0,000278 USD tiền GPU cho 1.000 request. Ngân sách này chưa tính API, mạng, lưu trữ và nhân công.

Nếu trạm có lịch nghỉ cố định 8 giờ mỗi ngày, có thể chỉ chạy GPU 16 giờ, tốn 4 USD/ngày và bật trước ca đủ lâu để model sẵn sàng. Phương án này tiết kiệm tối đa 2 USD/ngày; nếu chi phí xử lý thủ công và gián đoạn của các kiện đến ngoài ca vượt 2 USD/ngày, giữ GPU suốt ngày sẽ rẻ hơn.
