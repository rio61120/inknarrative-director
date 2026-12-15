**Cảnh mục tiêu (để bạn hiểu ngữ cảnh, không phải để làm video):** video dọc 9:16, 5 giây, Rio đi bộ ngang qua một kim tự tháp trên sa mạc, đi từ trái sang phải màn hình, mặt hướng sang phải.

### A. Nền (3 file, cùng kích thước 1080×1920, khổ dọc 9:16)

Cảnh sa mạc ban ngày, trời quang, nắng vàng ấm; có một kim tự tháp lớn ở xa/trung cảnh, vài đồi cát; **phần mặt đất ở 1/3 dưới ảnh phẳng và trống** để nhân vật bước trên đó. Không có người, không có chữ.

| File | Nội dung |
| --- | --- |
| `bg_desert_pyramid_day.png` | Toàn cảnh hoàn chỉnh, nền đặc (không alpha). |
| `layer_far.png` | Chỉ trời và kim tự tháp ở xa, nền đặc. |
| `layer_near.png` | Chỉ mặt cát cận cảnh/đồi cát phía trước, **có alpha** (phần trời để trong suốt), khớp đúng vị trí với `bg_desert_pyramid_day.png`. |

`layer_far.png` và `layer_near.png` chồng lên nhau phải tái tạo gần như đúng `bg_desert_pyramid_day.png` (dùng cho hiệu ứng parallax).

### B. Chu kỳ bước đi của Rio (8 file, 1024×1536 mỗi file)

Rio nhìn **nghiêng sang phải** (theo `references/turnaround/right_profile.png`), đi bộ thong thả, thoải mái. Một chu kỳ bước hoàn chỉnh gồm 8 tư thế theo chuẩn hoạt hình (tay vung ngược chân), vòng lặp khép kín: tư thế 8 chuyển mượt về tư thế 1. Miệng khép, mắt mở nhìn về phía trước, không biểu cảm đặc biệt.

| File | Tư thế |
| --- | --- |
| `walk_01_contact_right.png` | Tiếp đất: chân phải duỗi phía trước, chạm gót |
| `walk_02_down_right.png` | Hạ thấp: trọng lượng dồn lên chân phải |
| `walk_03_passing_right.png` | Đi qua: chân trái vung ngang chân phải, người ở điểm cao hơn một chút |
| `walk_04_up_right.png` | Nâng: đẩy bằng chân phải, chân trái vươn ra trước |
| `walk_05_contact_left.png` | Tiếp đất: chân trái duỗi phía trước, chạm gót |
| `walk_06_down_left.png` | Hạ thấp: trọng lượng dồn lên chân trái |
| `walk_07_passing_left.png` | Đi qua: chân phải vung ngang chân trái |
| `walk_08_up_left.png` | Nâng: đẩy bằng chân trái, chân phải vươn ra trước |

**Không đeo ba lô và không tai nghe** (ảnh `right_profile.png` có ba lô, nhưng các tư thế hiện có của dự án không có, và ba lô là phụ kiện tùy chọn); các đường kẻ ngang trên ảnh tham chiếu là chú thích, không vẽ lại. Giữ trang phục, tỷ lệ đầu thân và kích thước **y hệt nhau giữa 8 tư thế**; chỉ chân, tay vung và độ cao thân thay đổi. Không bóng đổ dưới chân (dự án sẽ tự thêm bóng).
