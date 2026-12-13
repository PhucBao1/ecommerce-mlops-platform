# PR/FAQ — Storefront và agent mua sắm

> Trạng thái: Draft · Ngày: 12/12/2026 · Kiểu: Amazon "working backwards" (thông cáo < 1 trang, FAQ ≤ 5 trang) — xem `docs/DOCUMENTATION_PLAN.md`
> Persona: P1, P2 (`PERSONAS.md`). Lát cắt: 1–2 (`ROADMAP.md`).

## Thông cáo (giả định ngày ra mắt)
**Mua sắm bằng lời nói thường: storefront mới tìm đúng món và để agent làm hộ đến mức bạn cho phép**

Người mua thường phải thử nhiều từ khóa và lọc nhiều lần mới ra món mình muốn. Storefront mới hiểu câu hỏi đời thường — "nồi chiên không dầu nhỏ cho 2 người dưới $60" — và trả về kết quả kết hợp tìm theo từ khóa và theo ý nghĩa, xếp hạng theo sở thích của từng người.

Agent mua sắm đi kèm làm việc theo bốn mức do người mua chọn: chỉ tư vấn; làm theo chỉ dẫn; chọn hộ rồi để người mua tự thanh toán; hoặc tự mua trong hạn mức đã đặt. Mọi hành động làm thay đổi giỏ hàng hay đơn hàng đều hiện thẻ để người mua Duyệt hoặc Từ chối, và agent không bao giờ ưu tiên sản phẩm vì được trả tiền.

"Tôi đặt hạn mức $15 cho đồ dùng hằng tháng, agent mua lại đúng món cũ và báo tôi một dòng," — Minh, người mua thử nghiệm (giả định).

Bắt đầu bằng cách tìm kiếm trên trang chủ hoặc mở khung agent ở góc phải.

## FAQ khách hàng
**Agent có tự tiêu tiền của tôi không?** Chỉ ở chế độ 4, và chỉ sau khi bạn duyệt trước một "phiếu cho phép" (mandate mở): số đơn, hạn mức, danh mục, thời hạn. Mỗi phiếu dùng một lần; đơn nằm ngoài các điều kiện đó bị từ chối. Ở chế độ 3, bạn duyệt đúng giỏ hàng rồi tự thanh toán. Bạn được báo ngay khi agent đặt đơn và hủy ủy quyền bất cứ lúc nào.
**Kết quả gợi ý có bị quảng cáo chi phối?** Không có vị trí trả tiền trong kết quả của agent. Gợi ý ghi rõ lý do.
**Dữ liệu của tôi dùng để làm gì?** Để cá nhân hóa trong phạm vi bạn đồng ý; xem, sửa, xóa được (`docs/security/DATA_PRIVACY.md`).

## FAQ nội bộ
**Vì sao cần, khi đã có chatbot?** Chatbot hiện tại chỉ trả lời; nghiên cứu cho thấy giá trị nằm ở hành động có kiểm soát và sự tin tưởng (PRODUCT_RESEARCH_2 Phần II).
**Đo thành công thế nào?** OEC: chuyển đổi theo phiên. Guardrail: tỉ lệ hủy/đổi trả đơn do agent tạo, độ trễ p95, chi phí LLM mỗi phiên. Agent: pass^k trên bộ tác vụ mua sắm (`docs/quality/EVAL_PLAN.md`).
**Rủi ro lớn nhất?** Agent hành động sai (mua nhầm) và prompt injection từ nội dung sản phẩm/review → mô hình đe dọa `THREAT_MODEL_agent.md`.
**Phụ thuộc?** identity (token ủy quyền), catalog, search, cart-order, payment-sim, LLM gateway.
**Không làm (lần này):** thanh toán thật, ứng dụng di động, nhiều ngôn ngữ ngoài tiếng Việt/Anh.
