# S1 · Stack GPU của máy tôi

## Chuỗi từ phần cứng đến framework

| Tầng | Phiên bản trên máy đo | Vai trò trong pipeline |
|---|---|---|
| GPU | GeForce RTX 3050 Laptop GPU, 4096 MiB, compute capability 8.6 (`sm_86`) | Thực thi kernel và lưu tensor trong bộ nhớ GPU. |
| Driver NVIDIA | 610.78 trên Windows 11 | Quản lý GPU và cung cấp CUDA Driver API để runtime gửi lệnh xuống thiết bị. |
| CUDA runtime | CUDA 12.8 theo bản build của PyTorch | Cung cấp các thao tác cấp phát bộ nhớ, sao chép tensor và khởi chạy kernel. |
| cuDNN | 9.19.0 (giá trị PyTorch ghi nhận là `91900`) | Cung cấp các phép toán mạng nơ-ron đã tối ưu cho GPU, chẳng hạn phép tích chập. |
| PyTorch | `2.11.0+cu128`, Python 3.11.0 | Điều phối phép toán trên tensor CUDA và tự động tính gradient khi huấn luyện. |

```text
RTX 3050 Laptop (sm_86) → driver 610.78 → CUDA 12.8 → cuDNN 9.19.0 → PyTorch 2.11.0+cu128
```

Trên máy đo, `nvidia-smi` báo `CUDA UMD Version: 13.3`, tức mức CUDA mà driver hỗ trợ. Giá trị `torch.version.cuda = 12.8` cho biết phiên bản CUDA dùng để build bản PyTorch đang chạy. Driver này hỗ trợ chạy ứng dụng dùng CUDA 12.8. Kết quả kiểm tra môi trường ghi nhận `cuda_available: true`. [Dữ liệu môi trường](../../results/env.json) · [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/)

## Câu 1 · Wheel yêu cầu CUDA vượt mức driver hỗ trợ

Khi PyTorch khởi tạo CUDA, runtime có thể báo `CUDA driver version is insufficient for CUDA runtime version`. Lỗi xuất hiện tại giao diện giữa CUDA runtime của wheel và driver trên máy. Hai cách khắc phục là cập nhật driver đến phiên bản đáp ứng yêu cầu của wheel hoặc chọn wheel tương thích với driver hiện tại. [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/)

## Câu 2 · Image chỉ build cho `sm_90`

RTX 3050 Laptop có compute capability 8.6. Nếu image chỉ chứa kernel đã biên dịch cho `sm_90`, tiến trình có thể khởi động nhưng lần gọi kernel đó sẽ lỗi `no kernel image is available for execution on the device`. Cần build lại với mã máy cho `sm_86` hoặc kèm PTX có kiến trúc đích tương thích để driver biên dịch khi chạy. [NVIDIA Ampere Compatibility Guide](https://docs.nvidia.com/cuda/ampere-compatibility-guide/index.html)

## Nguồn và công cụ

Người dùng xác nhận máy chạy Windows 11. Phiên bản của các thành phần GPU lấy từ kết quả kiểm tra môi trường của bài lab và đầu ra trực tiếp của `nvidia-smi`. 