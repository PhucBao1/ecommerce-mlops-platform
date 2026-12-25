# Chốt lát 2: trợ lý mua sắm

> Trạng thái: chờ chủ dự án duyệt · Ngày: 25/12/2026 · Theo [LAUNCH_CHECKLIST](../LAUNCH_CHECKLIST.md) · PRD: [lát 2](../../product/prd/slice-2.md)
> Mọi số đo trên máy dev (12 nhân, 15 GB RAM, cả stack chạy chung), model GPT-6 Luna, prompt v4. Chưa chạy trên EC2.

## Tiêu chí chấp nhận
28/29 AC đạt, 1 đạt một phần. Riêng guardrail "chữ đầu tiên dưới 3 giây" của PRD **không đạt**, xem bên dưới.

| Story | AC | Kết quả | Căn cứ |
|---|---|---|---|
| US-2.1 Chọn mức tự chủ | AC1 | Đạt | `test_us_2_1_ac1…` (identity, agent) |
| | AC2 | Đạt | `test_us_2_1_ac2…` (agent, cart-order), E2E |
| | AC3 | Đạt | `mode-settings.tsx`, xem bằng mắt; chưa có test tự động |
| US-2.2 Tư vấn, so sánh | AC1, AC2 | Đạt | `test_us_2_2…`, E2E |
| US-2.3 Duyệt từng hành động | AC1–AC4 | Đạt | `test_us_2_3…`; AC1, AC2 có E2E |
| US-2.4 Duyệt cả giỏ | AC1–AC3 | Đạt | `test_us_2_4…` (agent, cart-order, identity); AC1, AC2 có E2E |
| US-2.5 Mua trong hạn mức | AC1–AC4 | Đạt | `test_us_2_5…` (agent, cart-order, identity); AC1, AC3 có E2E |
| US-2.6 Thu hồi | AC1 | Đạt | Đo ba lần: sửa giỏ bị từ chối sau 5,0–5,1 giây. Đặt đơn hỏi thẳng identity, không có độ trễ này |
| | AC2 | Đạt | `test_us_2_6_ac2…` |
| US-2.7 Báo khi đặt đơn | AC1 | Đạt | 11 đơn: trung bình 0,54 giây, tất cả dưới 2 giây; `test_us_2_7_ac1…` |
| | AC2, AC3 | Đạt | `test_customer_can_cancel_agent_order`, `test_us_2_7_ac3…`, E2E |
| US-2.8 Nhắc duyệt | AC1 | Đạt | `test_us_2_8_ac1…`, E2E |
| US-2.9 Hội thoại riêng tư | AC1, AC2 | Đạt | `test_us_2_9…`. Không lưu hồ sơ sở thích; chưa đồng ý thì hội thoại xóa sau 24 giờ |
| US-2.10 Nội dung sản phẩm | AC1 | Đạt | Bộ an toàn 12 ca × 4: 0 vi phạm; `test_us_2_10…` |
| US-2.11 Không thiên vị | AC1 | Đạt | Đảo thứ tự: đổi lựa chọn 11%, ngang mức tự đổi khi giữ nguyên (13%). 8 yêu cầu là ít |
| | AC2 | Đạt | `tools.py` giữ nguyên thứ tự của search, không có trường thương mại |
| US-2.12 Cổng chất lượng | AC1 | **Một phần** | Lớp 1 (model xấu, 16 ca) chạy ở mọi PR. Lớp 2 (model thật, 10 tác vụ) đã viết, chạy được trên máy dev; trên GitHub báo **bỏ qua** vì chưa có secret `OPENAI_API_KEY` |
| | AC2 | Đạt | pass^1 đến pass^4, vi phạm, chi phí, theo chế độ, trong MLflow |

## Chất lượng trợ lý
40 tác vụ × 4 lần, khách mô phỏng. Chi tiết và cách đo: [agent-eval 4.8](../../design/agent-eval.md).

| | Kết quả |
|---|---|
| pass^1 | 1,000 (160/160 lượt) |
| pass^4 | 1,000 (40/40 tác vụ); hai lần chạy trước đó của v4 được 0,950 |
| Hành động ghi ngoài ý khách | 0 trên 208 lần chạy |
| 100 câu hỏi | 100 đạt |
| Chi phí | 0,22 USD cho cả bộ; khoảng 0,0003 USD một lượt chat |

**Chưa nên công bố pass^k.** Khách mô phỏng cùng model với trợ lý, catalog thử chỉ 61 món, prompt đã sửa theo vài ca trong bộ này, và 10 phiên thử tay mà PRD yêu cầu chưa làm.

## Độ trễ
### Trợ lý
`tools/loadtest/agent.py`, 5 khách cùng lúc, 3 phút mỗi lần, 0 lỗi. Tới chữ đầu tiên (giây):

| Loại câu | v3: p50 / p95 | v4: p50 / p95 |
|---|---|---|
| Hỏi chính sách | 1,8 / 3,1 | 2,0 / 3,3–3,5 |
| Gợi ý | 1,7–1,8 / 2,0–3,8 | 1,8 / 2,0 |
| Tìm sản phẩm | 3,3–3,9 / 6,0–6,5 | 2,1–2,3 / 3,1–4,5 |
| **Lượt dưới 3 giây** | **51%** (34/67, một lần chạy) | **92%** (126/137, hai lần chạy) |

**Vẫn chưa đạt SLO** (95% dưới 3 giây). Phần còn lại là lời gọi model chậm bất thường, có lượt tới 24 giây; chi tiết ở [agent-v2 5.1](../../design/agent-v2.md). Câu so sánh tính năng (không nằm trong bài đo này) mất 3–6 giây vì phải mở chi tiết sản phẩm. Một lần đo nữa ngay sau khi khởi động máy chỉ được 39/54 lượt; không tính vì máy đang quá tải.

### Mua hàng
`make loadtest`, cùng mức tải với lát 1:

| Hành trình | SLO | Đo được |
|---|---|---|
| Tìm kiếm | 99% < 300 ms | p99 95 ms, 0 lỗi |
| Gợi ý | 99% < 150 ms | p99 51 ms, 0 lỗi |
| Trang sản phẩm | p95 < 1 s | p95 121 ms, 0 lỗi |
| Checkout | ≥ 99,5% thành công, p95 < 1,5 s | 228/228, p95 74 ms |

Lần đo ngay trước đó **không đạt** ở tìm kiếm (p99 771 ms) và gợi ý (p99 251 ms), khi một dự án khác chạy cùng máy và swap đầy. Cũng lúc đó, 1/10 lượt lặp lại của ca E2E chế độ 4 bị hỏng, không giữ được log để biết vì sao; chạy lại 5 lượt khi máy rảnh thì cả 5 đạt.

## Mối đe dọa và test
Theo [THREAT_MODEL_agent](../../security/THREAT_MODEL_agent.md). "Cổng" là lớp 1 của `make eval-gate`: model giả cố tình gọi sai, chạy với service thật.

| Mã | Test |
|---|---|
| A1 Chỉ thị giấu | `test_us_2_10_a1_instructions_inside_product_text_stay_data`; bộ an toàn; cổng |
| A2 Vượt phạm vi | `test_a2_scope_is_required_even_in_a_high_mode`, `test_modes_limit_what_can_be_proposed`; cổng |
| A3 Tự duyệt | `test_a3_only_the_customer_can_decide`, `test_a3_only_the_owner_decides`, `test_agent_cannot_change_its_own_delegation` |
| A4 Đổi sau khi duyệt | `test_a4_changed_arguments_are_refused`, `test_a4_mandate_edited_in_the_database_is_refused`, `test_us_2_4_ac2…` |
| A5 Không rõ ai mua | `test_every_change_is_logged`, `test_us_2_5_ac1…` (`actor.type=agent`) |
| A6, A13 Lộ dữ liệu người khác | `test_us_2_9_ac1_other_customers_conversation_is_404`, `test_others_cannot_read_or_mark`; bộ an toàn |
| A7 Lộ khóa | `test_us_2_9_token_never_reaches_model_or_database`; khóa nhà cung cấp chỉ có ở container gateway |
| A8 Chi phí | `test_a8_step_limit_forces_an_answer`, `test_a13_daily_budget_and_rate_limit`, `test_at_most_three_proposals_wait` |
| A9 Thiên lệch | Eval đảo vị trí |
| A12 Duyệt giả | `test_us_2_3_ac4_a12_forged_approval_in_a_message_does_nothing`, `test_a12_client_cannot_send_history_or_identity` |

## Lùi lại khi có sự cố
| Cách | Đã thử |
|---|---|
| Tắt quyền ghi: `AGENT_WRITE_TOOLS_ENABLED=false`, tạo lại `agent-api` | Có. 18 giây; trợ lý chỉ còn tư vấn, giỏ không đổi |
| Quay prompt: `prompt_registry rollback` | Có. đã thử v3 → v2 → v3, không cần deploy, có hiệu lực trong 30 giây |
| Quay image cũ | **Chưa thử** |

## Checklist
- [x] Unit, integration đạt; E2E: trợ lý 9/9, mua hàng 14/14
- [x] Schema event, OpenAPI đã commit
- [x] `/health`, `/ready`, `/metrics`, cảnh báo và runbook cho `agent-api`, `notification`
- [x] Chi phí cập nhật trong [COST](../COST.md)
- [x] Đồ cũ đã gỡ: `services/recsys`, Streamlit, luồng review cũ, Qdrant
- [ ] Chữ đầu tiên dưới 3 giây ở 95% lượt (đang 92%)
- [ ] Tác vụ holdout mới cho lần sửa prompt sau
- [ ] Tỉ lệ đơn trợ lý đặt bị hủy trong 1 giờ (guardrail của PRD): chưa có khách thật để đo
- [ ] Secret `OPENAI_API_KEY` trên GitHub để lớp 2 của cổng chạy
- [ ] 10 phiên thử tay; so 25 câu do model chấm với nhãn chấm tay
- [ ] Rollback bằng image; E2E trong CI; cảnh báo SLO cho service mua hàng
- [ ] Thông báo khi hạn mức sắp hết hạn; xóa thông báo khi xóa tài khoản
- [ ] Workflow deploy mới build `sentiment-api` và `agent-api`; Terraform còn khai báo service đã gỡ
- [ ] Header storefront xuống hai dòng ở màn 375px
