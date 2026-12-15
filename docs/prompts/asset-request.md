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

<!-- REQUEST_INPUT -->

## Cách giao

Trả về **một ZIP** gồm các PNG đúng tên, cộng `provenance.md` ghi: công cụ dùng, prompt thực tế cho từng file, các ảnh tham chiếu đã đưa vào công cụ. Không tự nhận "đã duyệt"; việc duyệt chất lượng do người dùng làm.
