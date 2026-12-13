# Design doc: external-agent-api

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 5 · Service: mcp-gateway (mở rộng `mcp_server.py`), identity, cart-order
Liên quan: [PRD lát 5](../product/prd/slice-5.md), [delegation-and-mandates](delegation-and-mandates.md) mục 4.5, [identity-and-auth](identity-and-auth.md), [agent-v2](agent-v2.md), [THREAT_MODEL_agent](../security/THREAT_MODEL_agent.md), [PRODUCT_RESEARCH mục 8.4](../../PRODUCT_RESEARCH.md)

## 1. Bối cảnh và phạm vi
- Agentic commerce (PRODUCT_RESEARCH 8.4): ACP (OpenAI + Stripe), AP2 (Google), UCP (Shopify + Google) — người bán vẫn là bên bán chính thức, người dùng xác nhận, có bằng chứng ủy quyền.
- Hiện có `recsys_api/mcp_server.py` (FastMCP, transport **stdio**) với tool `get_recommendations(customer_id)`, `search_products`, `get_product_detail` — **không xác thực**, nhận `customer_id` từ tham số.
- Phạm vi: cho agent bên ngoài (ví dụ một trợ lý AI của người dùng) tìm sản phẩm, tạo giỏ và checkout **thay mặt một user của sàn**, qua MCP có OAuth.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** MCP server qua HTTP tuân thủ phần authorization của đặc tả MCP; user cấp quyền qua Keycloak; mua hàng vẫn đi qua mandate; một agent "người mua bên ngoài" kiểm thử đầu-cuối.
- **Không phải:** tích hợp thật với ChatGPT/Gemini; chữ ký AP2 đầy đủ (chỉ đánh giá khoảng cách).

## 3. Sản phẩm (lớp 1)
- User vào trang "Ứng dụng đã kết nối" để thấy và thu hồi các agent bên ngoài đã được cấp quyền.
- Lần đầu agent bên ngoài kết nối: user đăng nhập Keycloak và đồng ý phạm vi ("xem sản phẩm", "sửa giỏ", "đặt hàng trong giới hạn mandate").
- Mọi đơn qua agent ngoài cần mandate (chế độ 3 hoặc 4) duyệt trên **storefront** (nơi lấy đồng ý tin cậy), không trên giao diện của agent ngoài.

## 4. Kỹ thuật (lớp 2)
### 4.1 Theo đặc tả MCP authorization
Đặc tả MCP (bản 2025-06-18 trở đi) quy định:
- MCP server được bảo vệ đóng vai **OAuth 2.1 resource server** ([MCP authorization](https://modelcontextprotocol.io/specification/draft/basic/authorization) 📗).
- MCP server **phải** cài OAuth 2.0 Protected Resource Metadata (RFC 9728) để chỉ ra authorization server; client phải dùng metadata này để tìm authorization server ([MCP authorization](https://modelcontextprotocol.io/specification/draft/basic/authorization/index) 📗).
- Authorization server phải cài OAuth 2.1; Dynamic Client Registration là nên có ([bản 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) 📗).
- Client gửi `Authorization: Bearer <token>`, server phải kiểm token.
- Server trả 401 kèm `WWW-Authenticate` trỏ tới metadata ([hướng dẫn MCP](https://modelcontextprotocol.io/docs/draft/tutorials/security/authorization.md) 📘).
- SDK Python có `mcp.server.auth` cài vai trò resource server với interface `TokenVerifier` ([MCP Python SDK](https://py.sdk.modelcontextprotocol.io/authorization/index.md) 📘).

Áp dụng:
| Vai trò OAuth | Trong dự án |
|---|---|
| Authorization server | Keycloak (realm `ecom`) |
| Resource server | `mcp-gateway` (HTTP, sau Traefik `mcp.localhost`) |
| Client | Agent bên ngoài (đăng ký client trước; DCR *để sau*) |
- `/.well-known/oauth-protected-resource` trả `authorization_servers: [issuer Keycloak]`.
- Token phải có audience = `mcp-gateway`; gateway **đổi** token đó (token exchange, identity-and-auth 4.3) sang token audience từng service khi gọi xuống — không chuyển tiếp token của client.

### 4.2 Tool MCP
| Tool | Gọi | Scope |
|---|---|---|
| `search_products`, `get_product` | search, catalog | `catalog:read` |
| `get_cart`, `add_to_cart`, `remove_from_cart` | cart-order | `cart:write` |
| `request_cart_approval` | identity (mandate đóng, chế độ 3) → trả link storefront để user duyệt | `checkout:request` |
| `checkout_with_mandate(mandate_id)` | cart-order (chế độ 4) | `checkout:request` |
| `get_order_status` | cart-order | `order:read` |
Không còn tham số `customer_id` — user là `sub` của token.

### 4.3 Đối chiếu ACP/AP2/UCP
Bảng ánh xạ chi tiết ở delegation-and-mandates 4.5. Khoảng cách chính với AP2: không có chữ ký số của user/agent, một miền tin cậy. Ghi lại để làm tiếp nếu muốn tương thích thật.

### 4.4 Agent bên ngoài để kiểm thử
`tools/external_buyer_agent/`: client MCP dùng OAuth (authorization code + PKCE với user test), chạy các tác vụ của agent-eval qua MCP → so kết quả với agent nội bộ.

## 5. ML/AI (lớp 3)
Dùng lại bộ tác vụ agent-eval chạy qua MCP; đo thêm: tỉ lệ agent ngoài kết thúc đúng khi cần user duyệt trên storefront.

## 6. Vận hành (lớp 4)
- Rate limit theo client OAuth ở Traefik.
- Metric: lời gọi tool theo client, lỗi 401/403, mandate bị từ chối.

## 7. Bảo mật và quyền riêng tư
- Agent ngoài là **bên không tin cậy**: chỉ thấy dữ liệu theo scope; không bao giờ tự duyệt mandate (duyệt chỉ trên storefront, A3/A12).
- Thu hồi: xóa consent của client trong Keycloak + mandate liên quan.
- Mô tả sản phẩm trả cho agent ngoài có thể bị agent đó coi là chỉ thị — rủi ro phía họ, nhưng sàn vẫn kiểm mọi hành động ở server.

## 8. Phương án đã cân nhắc
- REST API công khai không theo MCP: được (UCP hỗ trợ cả REST), nhưng MCP có sẵn chuẩn authorization và đang là cách phổ biến để agent dùng tool.

## 9. Câu hỏi mở
- Dynamic Client Registration trên Keycloak cho MCP client: bật hay đăng ký tay? *Chưa research cấu hình Keycloak.*

## 10. Nguồn
[MCP — Authorization (draft)](https://modelcontextprotocol.io/specification/draft/basic/authorization) 📗 · [MCP — Authorization 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization) 📗 · [MCP — Authorization tutorial](https://modelcontextprotocol.io/docs/draft/tutorials/security/authorization.md) 📘 · [MCP Python SDK — Authorization](https://py.sdk.modelcontextprotocol.io/authorization/index.md) 📘 · Code: `recsys_api/mcp_server.py`.
