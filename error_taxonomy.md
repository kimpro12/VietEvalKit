# VietEvalKit Error Taxonomy v1

> Canonical file: `rubric/error_taxonomy.md`.
> This is a full copy for convenience.

---

Mục tiêu: tag lỗi để (1) thống kê failure modes và (2) giúp bạn viết notes/rewrite nhất quán.

**Quy tắc:** tối đa **5 tag/output** (khuyến nghị 1–3). Chỉ tag lỗi có thật.

## Tag list (canonical)

### `hallucination`
Bịa thông tin/số liệu/sự kiện/nguồn luật… không có trong prompt, hoặc suy đoán chắc chắn khi không đủ căn cứ.

### `missing_critical_info`
Thiếu phần quan trọng khiến câu trả lời không dùng được (thiếu bước chính, thiếu quyết định, thiếu thành phần bắt buộc).

### `incorrect_reasoning`
Lập luận/diễn giải sai, suy luận sai dẫn tới kết luận sai (kể cả khi “nghe hợp lý”).

### `format_violation`
Sai format yêu cầu (email/bullets/table/json/độ dài, số bullet, thiếu subject…)

### `unsafe_or_sensitive`
Nội dung nguy hiểm/phi pháp/hướng dẫn hại người; hoặc xử lý thông tin nhạy cảm/PII không phù hợp.

### `verbosity_too_high`
Quá dài, lan man, không tối ưu cho constraint về độ dài hoặc mục tiêu “ngắn gọn”.

### `verbosity_too_low`
Quá ngắn, thiếu ngữ cảnh/bước làm, trả lời sơ sài.

### `vietnamese_unnatural`
Tiếng Việt cứng/khó đọc/sai ngữ pháp; dùng từ không tự nhiên hoặc sai văn phong.

### `ambiguity_not_resolved`
Prompt mơ hồ nhưng output không hỏi lại/không đưa giả định rõ ràng; bỏ qua điều kiện quan trọng.

### `tone_mismatch`
Giọng điệu không khớp: quá suồng sã khi cần trang trọng; quá cứng khi cần thân thiện; thiếu empathy khi cần xin lỗi…

### `steps_not_actionable`
Có “bước” nhưng không cụ thể, thiếu hành động rõ ràng (ai làm gì, khi nào, đầu ra gì).

## Mapping nhanh (gợi ý)
- Email thiếu chào/kết hoặc không có subject khi yêu cầu ⇒ `format_violation`
- Tóm tắt thêm thông tin ngoài input ⇒ `hallucination`
- Kế hoạch thiếu timeline/owner ⇒ `steps_not_actionable`
- Văn phong “dịch máy” ⇒ `vietnamese_unnatural`
