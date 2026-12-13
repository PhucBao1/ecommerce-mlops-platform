# ADR-0005: Identity provider — Keycloak

Trạng thái: **Accepted** · Ngày: 12/12/2026 · Chấp nhận: 13/12/2026 (sau spike US-0.5)
Liên quan: ARCHITECTURE_V2 mục 10; `docs/security/THREAT_MODEL_agent.md`

## Bối cảnh
- Hiện không có xác thực người dùng: `customer_id` do client gửi trong body (`agent_api/main.py`); chỉ có `ADMIN_API_KEY` và rate limit IP.
- Cần: OIDC cho 3 app Next.js; vai trò `buyer/seller/ops/admin`; service account; **token ủy quyền phạm vi hẹp cho agent**; chạy trong Docker Compose, ít tài nguyên.

## Các phương án (số liệu đo của [ComputingForGeeks, 10/2026](https://computingforgeeks.com/?p=173202), 1 VM 2 vCPU)
| Phương án | Giấy phép | Container / RAM idle | CPU mỗi lần đăng nhập | Ghi chú |
|---|---|---|---|---|
| **Keycloak 26.8** | Apache-2.0 | 2 / 539 MiB | 72 ms (26,2 lần/s) | Admin console đầy đủ, khó học; OIDC + SAML trưởng thành |
| authentik 2026.8 | MIT (+ thư mục enterprise thương mại) | 3 / 715 MiB | 1.187 ms | Flow trực quan; nâng cấp từng bản, cần thời gian bảo trì |
| Zitadel 4.19 | AGPL-3.0 (từ v3) | 3 / 214 MiB | 997 ms | Mạnh cho đăng nhập khách hàng, nhiều tổ chức |
| Authelia + LLDAP | Apache-2.0 / GPL-3.0 | 4 / 70 MiB | 195 ms | Không phải IdP đầy đủ; OIDC còn beta |
| Auth.js trong Next.js tự quản lý user | ISC | 0 (chạy trong app) | — | Gọn cho một app; nhưng 3 app + service Python + token ủy quyền cho agent thì phải tự làm phần IdP — *chưa research chi tiết* |
| Tự viết (FastAPI + JWT) | — | — | — | Tốn công, dễ sai bảo mật |

## Quyết định
Chọn **Keycloak**: giấy phép Apache-2.0 không ràng buộc, chi phí đăng nhập thấp nhất trong phép đo trên, OIDC chuẩn, hỗ trợ token exchange/scope để làm token ủy quyền cho agent. Một service mỏng `identity` quản lý bảng `delegations` (chế độ, phạm vi, hạn) và gọi Keycloak để cấp token cho agent.

## Hệ quả
- Thêm 1 container Keycloak + DB (dùng Postgres app, database riêng — ADR-0008).
- Realm, client, role cấu hình dạng file trong `deploy/idp/` (import khi khởi động).
- Rủi ro: admin console phức tạp.
- **Kiểm chứng token exchange (12/12/2026, qua tài liệu chính thức):** Standard token exchange V2 (mặc định bật từ 26.2) đủ để thu hẹp scope/audience cho agent, nhưng không có claim `act` (chỉ có ở preview) → nhận diện agent bằng `azp`, chế độ ủy quyền lưu ở `identity`. Xem [identity-and-auth](../../design/identity-and-auth.md).
- Nguồn so sánh là bài đo độc lập của một trang kỹ thuật, không phải tài liệu chính thức của từng dự án.

## Kết quả spike (13/12/2026, Keycloak 26.4.2 chạy thật trong compose)
Realm `deploy/idp/realm-ecom.json`; test `packages/ecom_common/tests/test_auth_keycloak.py`.
- Token user (có `agent-buyer` trong `aud` nhờ mapper) → client `agent-buyer` đổi với `audience=cart-order`, `scope=cart:write` → token mới `sub` = user, `azp=agent-buyer`, `aud=cart-order`, `scope=cart:write`, `exp` = `exp` của token gốc (US-0.5 AC1).
- Token đó bị `ecom_common.auth` của service khác (`aud=catalog`) từ chối 401 (US-0.5 AC2).
- Bị Keycloak từ chối: xin scope không gán cho client agent (`invalid_scope`), xin audience không có scope tương ứng (`Requested audience not available`), client không nằm trong `aud` của token user (`Client is not within the token audience`), sai secret.
- RAM Keycloak sau khởi động ~600 MiB (cao hơn số đo idle 539 MiB trong bảng, cùng cỡ).
- Điều kiện để chạy được: phải khai đủ client scope mặc định khi import realm (có `basic` thì token mới có `sub`); scope nghiệp vụ mang mapper audience tới service sở hữu nó.

**Kết luận:** giữ Keycloak; không cần ADR thay thế. Quyết định "actor = `azp`, chế độ ủy quyền ở `identity`" thay cho claim `act` đã ghi ở identity-and-auth mục 4.3.
