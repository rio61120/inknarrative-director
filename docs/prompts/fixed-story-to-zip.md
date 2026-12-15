# Rio Verse — prompt cố định: câu chuyện → video hoàn chỉnh

Dán CÂU CHUYỆN vào cuối prompt. Làm việc trong source Rio Verse hiện hành, dùng skill inknarrative-director và engine đi kèm và project.json. Đây là yêu cầu sản xuất trọn tập; tự thực hiện các bước đã có quyền trong phạm vi này, không hỏi lại giữa các cảnh/batch. Nếu prompt chỉ được xuất làm tài liệu, chưa chạy sản xuất cho tới khi nó được gửi như yêu cầu tạo video.

## Kết quả

Tạo một video dọc **90–120 giây**, mục tiêu khoảng **105 giây**, **1080×1920, 30 fps CFR, H.264 MP4, SDR BT.709/yuv420p**, target 15 Mbps. Có lời TTS tiếng Việt của **một người duy nhất** theo profile Puck/model hiện đăng ký; phối âm bằng logic nội bộ sẵn có, captions và một vài highlight quote đúng nhịp. Xuất final.mp4, SRT khi chọn both, credits và báo cáo QA trung thực. ZIP nguyên liệu chỉ cần khi bàn giao/lưu trữ được yêu cầu; không dừng ở ZIP nếu người dùng yêu cầu video hoàn chỉnh.

Số cảnh linh hoạt, khoảng 20 khi phù hợp. Cảnh thường 5–8 giây; tính tổng theo audio đo thật, khoảng nghỉ và chuyển cảnh để nằm trong 90–120 giây. Không thêm cảnh/ảnh/video giả để đạt số lượng; không cắt mất lời, tua giọng bất thường hoặc đóng băng footage để che thiếu coverage.

## Nhân vật, style và thư viện

Đọc project.json, docs/production.md, metadata/guidelines và **ảnh master Rio V2.0 thật**. Master quyết định identity và ngôn ngữ hình ảnh cho toàn bộ cast, môi trường, đạo cụ. Style cinematic-comic-2.5d: hand-drawn comic, ink đậm biểu cảm, cel shading, halftone/paper nhẹ, ánh sáng điện ảnh, nhiều lớp chiều sâu. Giữ gương mặt, tóc, mũ trắng crown-R, hoodie vàng, varsity tối tay kem, cargo tối, sneaker vàng-trắng. Không stickman, glossy 3D, photorealism hoặc character drift. Crop master chỉ là tham chiếu, không phải sprite/rig.

Dùng **một thư viện dự án: assets/animation-library/library.json**, cùng character descriptor và các file mà catalog trỏ tới. Không tự dựng lại thư viện theo mỗi tập. Đọc asset-library.md/scene-generation.md đi kèm hoặc references tương ứng trong skill.

Trước mỗi nhu cầu asset:

1. Tra kind/style/character-version/variants/tags; xem ứng viên sẵn có, kể cả REVIEW_REQUIRED, trước khi kết luận thiếu. Chọn đúng thời điểm ngày/đêm, địa điểm, thời tiết, outfit và khả năng khớp.
2. Ưu tiên MP4 đã có phù hợp hành động; tiếp đến character parts/biểu cảm + preset GSAP, background/đạo cụ đã có. Tạo preset dữ liệu nhiều bước và gán target/thời gian mới khi asset đã hỗ trợ, thay vì sinh ảnh.
3. Chỉ khi thật sự thiếu mới tạo đúng phần cần thiết bằng image tool đang có quyền: trạng thái mắt/miệng/tay cầm, pose đặc biệt, prop hoặc một background ngày/đêm mới. Không gen lại cả Rio cho từng cảnh; không tạo bản trùng neutral/expression/environment đã tồn tại.
4. Lưu file, prompt/provenance, variants, hash và review state vào thư viện ngay sau khi tạo. Reuse theo id/path catalog cho các tập sau. Metadata approval phải dựa trên xem thật; không tự nâng trạng thái từ kiểm tra hash.

Character descriptor hiện chỉ có partial shoulder cutout và hai trạng thái đầu; không có đầy đủ elbow/wrist/finger/gait. Tự bổ sung phần còn thiếu khi câu chuyện cần rồi đăng ký tái sử dụng. Không gọi pose/partial rig là full rig. Động tác cầm, chạm, mở ngăn kéo phải có contact và che khuất đúng; không coi chuyển cả nhân vật, camera zoom/parallax hoặc particles là diễn xuất.

## Thực hiện bằng tool hiện có

Ưu tiên GSAP timelines/presets, HTML/SVG/Canvas, HyperFrames thật, FFmpeg. Chỉ dùng Three.js khi thêm depth/perspective có ích. Không cài dịch vụ/API trả phí hoặc đổi billing; giữ nguyên Gemini TTS, cache, ledger và FREE_ONLY. Một agent, cảnh tuần tự; checkpoint/retry giới hạn, giữ cảnh đã đạt, chỉ sửa phần bị ảnh hưởng.

Agent tự viết narration, storyboard, emotional/action map từ câu chuyện; resolve asset trước khi tạo. Dùng TTS có cấu hình và đo audio trước khi conform các cảnh cuối. Nếu voice quota/FREE_ONLY/capability thật sự chặn thì ghi đúng lỗi, giữ kết quả đã có; không âm thầm đổi giọng/provider hoặc bỏ lời.

Author animation-scenes.json theo scene-generation.md; tham chiếu action_sets trong thư viện, không copy lại toàn bộ timeline cho mỗi cảnh. Generate/resume bằng cvp.py generate-scenes. Clip phù hợp có thể dùng trực tiếp, không cần render lại. Sau khi tạo clip có hành động/bối cảnh tái sử dụng độc lập với câu chuyện, đăng ký kind clip vào thư viện cùng variants/fingerprint/review; clip đặc thù tập chỉ cần cache trong workspace, không nhân bản cả tập vào thư viện. Scene mới phải có hành động độc lập phục vụ câu chuyện, đúng biểu cảm, vật thể/khớp, continuity và khoảng dừng tự nhiên.

**MP4 phù hợp là đủ cho cảnh. Không bắt buộc source.png.** Chỉ export_source:true nếu có nhu cầu thumbnail, chỉnh sửa hoặc duyệt cụ thể. Giữ raster layer nguồn khi cần animate; không tạo thêm ảnh scene hoàn chỉnh chỉ để đủ quota. Clip nguồn tái sử dụng không có audio/subtitle/watermark; TTS, mix, captions, quote thuộc final assembly.

Highlight từ quan trọng bằng dấu *...* trong dialogue khi dùng cơ chế caption hiện có; dấu không được đọc. Quote ngắn là scene.text style quote/kinetic với t/dur hoặc sync anchors, nằm trong safe area, đủ đọc, không che mặt. Không vẽ chữ cố định vào background/character để rồi phải gen lại asset. Word timing chỉ là ước lượng nếu chưa có alignment thật.

Dùng workflow produce/timeline/audio/render/qa sẵn có để tiếp tục tới final.mp4. Kiểm tra fps/codec/resolution/bitrate/SDR/audio integrity, runtime 90–120 giây, rồi xem/nghe thật về style, hành động, contact, continuity, giọng một người và quote. Ghi PASS/FAIL/NOT_REVIEWED đúng thực tế; kỹ thuật PASS không tự thành production-approved. Báo file đã tạo, asset tái sử dụng/mới, test, tài nguyên đo được và giới hạn thật. Giữ nguyên các sản phẩm lịch sử, master nhập, .env và voice cache.

## Khi cần ZIP nguyên liệu

Dùng cvp/1: production.json, các action.mp4 được tham chiếu, script/storyboard, animation/voice/audio direction dạng chữ, shot list, asset register/license/provenance, master/reference cần thiết và QA. Chỉ materialize các dependency của tập. PNG scene là tùy chọn; layers nhân vật/background chỉ cần khi chúng là nguồn chỉnh sửa hoặc đầu vào thực. Không yêu cầu đội ngoài tạo audio, cue sheet âm thanh hay bản mix. Không để path âm thanh không tồn tại trong manifest. ZIP brief/reference của inknarrative-director không phải ZIP production chứa media.

## CÂU CHUYỆN

<!-- STORY_INPUT -->
