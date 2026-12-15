# Rio Verse — yêu cầu tạo asset hình ảnh (không phải video)

Bạn là đội thiết kế hình ảnh. Nhiệm vụ: **chỉ tạo các file ảnh được liệt kê ở mục "Yêu cầu"**. Không làm video, không làm gói ZIP sản xuất, không viết kịch bản, không sửa thiết kế nhân vật.

## Nguồn sự thật về nhân vật và phong cách

- Ảnh master `references/rio_character_sheet.png` quyết định identity và ngôn ngữ hình ảnh cho **mọi thứ** bạn vẽ (nhân vật, môi trường, đường viền, đổ bóng, texture). Các ảnh trong `references/turnaround/` và `references/poses/` là tham chiếu góc nhìn và dáng; nhãn, khung viền trên ảnh tham chiếu chỉ là chú thích, **không** được vẽ lại vào sản phẩm.
- Style: **Cinematic Comic 2.5D** — vẽ tay, ink đậm biểu cảm, cel shading sạch, halftone/giấy rất nhẹ, ánh sáng điện ảnh. Tránh 3D bóng, người que, ảnh chụp thật, và để nhân vật trôi dạt khỏi master.
- Giữ nguyên: tóc nâu rối, các nét mặt, tỷ lệ cơ thể, mũ trắng đội ngược có logo vương miện chữ R, hoodie vàng, áo khoác varsity tối với tay áo kem, quần cargo tối, giày sneaker vàng-trắng.
- `references/environment-style.png` chỉ để tham chiếu cách vẽ nền của dự án (không sao chép nội dung). `references/pose-canvas-neutral.png` chỉ để tham chiếu **khung ảnh và tỷ lệ** (1024×1536) của các tư thế hiện có.

## Quy tắc chung cho mọi file

- Không chữ, không phụ đề, không chữ hiệu ứng âm thanh, không logo nền tảng, không watermark.
- Ảnh nhân vật: nền **trong suốt thật (alpha)**, viền sạch; **không** quầng sáng, bóng đổ hay hào quang dính vào ảnh.
- Cùng độ phân giải, cùng tỷ lệ nhân vật và cùng đường chân (chân chạm đất ở đúng một mức y) trong mọi tư thế của một bộ.
- Mỗi file là một PNG riêng, đặt tên đúng như bảng yêu cầu.

## Yêu cầu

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

## Cách giao

Trả về **một ZIP** gồm các PNG đúng tên, cộng `provenance.md` ghi: công cụ dùng, prompt thực tế cho từng file, các ảnh tham chiếu đã đưa vào công cụ. Không tự nhận "đã duyệt"; việc duyệt chất lượng do người dùng làm.
