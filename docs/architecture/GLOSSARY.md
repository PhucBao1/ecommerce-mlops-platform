# Thuật ngữ (Glossary)

> Trạng thái: Draft · Ngày: 12/12/2026 · Ngày xem lại: cuối lát cắt 1
> Theo phần 12 của arc42 ("ubiquitous language"). Mọi tài liệu, tên bảng, tên API, tên event dùng **cột "Tên trong code"**. Khi thêm khái niệm mới, thêm vào đây trước.

## Sản phẩm & người dùng
| Thuật ngữ (VI) | Tên trong code (EN) | Định nghĩa |
|---|---|---|
| Mặt tiền | surface | Một ứng dụng frontend phục vụ một nhóm người dùng: `storefront`, `seller`, `ops` |
| Người mua | buyer | Người dùng mua hàng; vai trò `buyer` |
| Người bán | seller | Chủ gian hàng; vai trò `seller`, gắn `seller_id` |
| Vận hành | ops | Nhân sự nội bộ kiểm duyệt, theo dõi thí nghiệm; vai trò `ops` |
| Quản trị | admin | Toàn quyền cấu hình; vai trò `admin` |
| Lát cắt | slice | Một giai đoạn phát hành chạy được từ frontend tới dữ liệu (0–5, xem `docs/product/ROADMAP.md`) |

## Thương mại
| Thuật ngữ (VI) | Tên trong code | Định nghĩa |
|---|---|---|
| Sản phẩm | product | Món hàng ở mức khái niệm (ví dụ "Áo thun cổ tròn X") |
| Biến thể | variant | Phiên bản mua được của sản phẩm (màu, cỡ); có SKU, giá, tồn kho riêng |
| Danh mục | category | Nút trong cây danh mục |
| Thuộc tính | attribute | Đặc tính có cấu trúc (màu, chất liệu…) theo taxonomy |
| Khung thuộc tính | taxonomy | Thuộc tính và giá trị cho phép của một nhánh hàng (`configs/taxonomy`) |
| Gợi ý thuộc tính | suggestion | Giá trị máy trích được kèm bằng chứng, chờ người bán quyết định |
| Bằng chứng | evidence | Đoạn nguyên văn trong nội dung sản phẩm ghi giá trị được gợi ý |
| Giỏ hàng | cart | Tập biến thể người mua định mua; một user có tối đa một giỏ đang mở |
| Đơn hàng | order | Yêu cầu mua đã gửi; có vòng đời trạng thái (xem dưới) |
| Giữ hàng | reservation | Khóa tạm số lượng tồn kho cho một đơn, có hạn (TTL) |
| Tồn kho | stock | Số lượng có thể bán của một biến thể |
| Thanh toán | payment | Giao dịch trả tiền cho một đơn qua `PaymentProvider` |
| Nhà cung cấp thanh toán | payment provider | Interface thanh toán: `simulated`, sau này `vnpay_sandbox`, `momo_sandbox`, `cod` |
| Trả hàng | return | Yêu cầu trả một số món của đơn đã giao; thực thể riêng, có vòng đời riêng (`docs/design/returns.md`) |
| Hoàn tiền | refund | Tiền trả lại người mua, một phần hoặc toàn bộ một payment |
| Sổ cái | ledger | Bút toán kép của mọi dòng tiền; chỉ thêm, không sửa, tổng mỗi giao dịch bằng 0 |
| Tiền giữ hộ | held | Tiền người mua đã trả, sàn giữ tới khi đơn `COMPLETED` |
| Phí sàn | fee | Phần sàn giữ lại khi nhả tiền cho người bán |
| Trả tiền người bán | payout | Lệnh rút số dư của người bán (giả lập) |

**Trạng thái đơn hàng:** `PENDING` → `AWAITING_PAYMENT` (đã giữ hàng, chờ cổng thanh toán; COD bỏ qua bước này) → `CONFIRMED` → `SHIPPED` → `DELIVERED` → `COMPLETED` (lát 3: người mua xác nhận hoặc sau 4 ngày); nhánh lỗi `REJECTED` (hết hàng), `CANCELLED` (thanh toán lỗi, hết hạn 15 phút hoặc người dùng hủy). Trả hàng không phải trạng thái của đơn. Chi tiết: `docs/design/checkout-saga.md`.

## Nguồn dữ liệu (ADR-0012)
| Thuật ngữ (VI) | Tên trong code | Định nghĩa |
|---|---|---|
| Tầng dữ liệu | data tier | Ba danh mục Amazon Reviews 2023 nạp đầy đủ vào Iceberg cho ML/phân tích (tiếng Anh) |
| Tập con catalog | catalog subset | Tới 20.000 sản phẩm chọn từ tầng dữ liệu, giữ tiếng Anh gốc (ADR-0015), phục vụ storefront |
| Sản phẩm gốc | parent_asin | ID sản phẩm trong Amazon Reviews 2023 = `products.source_id`; `asin` là biến thể (cỡ/màu) |
| Tiền (cent) | `*_cents` | Mọi số tiền là số nguyên cent USD, kèm `currency: "USD"` (ADR-0013); chỉ provider VNPay quy đổi sang VND và lưu `provider_amount`, `fx_rate` |
| Mẫu dev | dev sample, `DATA_ENV=dev` | Bản dữ liệu nhỏ chạy trên MinIO ở máy dev: tập con 20.000 sản phẩm cùng review của chúng, cộng 1% user; dữ liệu đầy đủ ở S3 (`DATA_ENV=aws`, ADR-0014) |

## Kiến trúc & dữ liệu
| Thuật ngữ (VI) | Tên trong code | Định nghĩa |
|---|---|---|
| Sự kiện | event | Thông điệp bất biến mô tả điều đã xảy ra, theo `EVENT_GUIDELINES.md` |
| Phong bì sự kiện | envelope | Các trường chung của mọi event (`event_id`, `actor`, `trace_id`…) |
| Hộp thư đi | outbox | Bảng lưu event trong cùng transaction với thay đổi nghiệp vụ |
| Saga | saga | Chuỗi transaction cục bộ có bước bù khi thất bại; checkout dùng saga điều phối |
| Bước bù | compensation | Transaction hoàn tác bước đã làm (ví dụ nhả hàng đã giữ) |
| Khóa idempotency | idempotency key | Khóa do client sinh để gọi lại an toàn một request tạo/đổi dữ liệu |
| Người thực hiện | actor | Ai gây ra hành động: `user`, `agent`, `system` |
| Backfill | backfill | Nạp hành vi lịch sử REES46 (đã ánh xạ) thẳng vào Iceberg, không qua Kafka |
| Simulator | simulator | Công cụ phát lại phiên REES46 bằng cách gọi API thật, sinh event sống có `simulated=true` |
| Phát lại | replay | Gửi lại message từ DLQ (`tools/replay_dlq.py`); không dùng cho REES46 |
| ID ẩn danh | anonymous_id | Cookie dài hạn cho khách chưa đăng nhập; ghép với `user_id` khi đăng nhập |

## Khuyến mãi & mô hình
| Thuật ngữ (VI) | Tên trong code | Định nghĩa |
|---|---|---|
| Vị trí gợi ý | slot | Chỗ hiện khối gợi ý: `home.for_you`, `pdp.similar`, `cart.complements` |
| Lần gợi ý | recommendation_id | Mã của một lần trả gợi ý, nối lượt trả với lượt hiển thị và lượt bấm |
| Cá nhân hóa | personalization | Đồng ý dùng lịch sử xem/mua để gợi ý; tắt thì trả hàng thịnh hành |
| Điểm cảm xúc | sentiment_score | Từ −1 (chê) tới 1 (khen), kèm `sentiment_model` cho biết ai chấm |
| Mã giảm giá | coupon | Mã áp ở checkout; có thể được cấp riêng cho user (`coupon_grants`) |
| Hiệu ứng tăng thêm | uplift (CATE) | Mức thay đổi hành vi **do** khuyến mãi gây ra ở một khách, so với không nhận khuyến mãi |
| Workspace (data agent) | workspace | Nhóm bảng Gold + mô tả + SQL mẫu theo một miền nghiệp vụ |
| Bản sao Gold | gold mirror | Bản chép bảng Gold sang Postgres chỉ đọc cho data agent |

## Agent & AI
| Thuật ngữ (VI) | Tên trong code | Định nghĩa |
|---|---|---|
| Agent mua sắm | buyer agent | Agent phục vụ người mua |
| Agent người bán | seller agent | Agent phục vụ người bán (tồn kho, giá, khuyến mãi) |
| Agent dữ liệu | data agent | Agent hỏi dữ liệu bằng ngôn ngữ tự nhiên trên dbt Gold |
| Ủy quyền | delegation | Bản ghi user cho phép agent hành động thay mình trong phạm vi, chế độ, thời hạn |
| Chế độ ủy quyền | delegation mode | 1 `advise` (tư vấn), 2 `execute` (thực hiện theo chỉ dẫn), 3 `select` (chọn hộ, user tự thanh toán), 4 `purchase_within_limits` (mua trong giới hạn) |
| Bản ghi duyệt | mandate | Theo AP2 v0.2 (Checkout Mandate): **mở** (`open`) = ràng buộc user duyệt trước cho chế độ 4, dùng một lần; **đóng** (`closed`) = đúng giỏ + giá; mọi đơn do agent tạo gắn với một mandate đóng. Tên "intent/cart mandate" của bản AP2 đầu **không dùng** |
| Hành động chờ duyệt | pending action | Lời gọi tool ghi của agent đang chờ user Duyệt/Từ chối, lưu phía server (`agent_db.pending_actions`) |
| Yêu cầu duyệt tool | tool approval | Bước giao diện hỏi user Duyệt/Từ chối trước khi tool ghi chạy |
| Cổng LLM | LLM gateway | Dịch vụ chung định tuyến mọi lời gọi LLM (LiteLLM Proxy) |
| Bí danh model | model alias | Tên logic (`chat-default`, `chat-cheap`, `judge`, `embed-default`) map sang model thật |
| BFF | BFF | Backend-for-frontend: route handler phía server của app Next.js, giữ token và gọi service nội bộ |
| azp | azp | Claim trong JWT cho biết client nào được cấp token; `agent-*` nghĩa là agent hành động thay user |
| Trao đổi token | token exchange | Đổi token của user lấy token mới phạm vi hẹp hơn cho agent (Keycloak standard token exchange) |
| pass^k | pass^k | Xác suất cả k lần chạy một tác vụ đều đúng (đo độ ổn định agent) |

## Đo lường
| Thuật ngữ (VI) | Tên trong code | Định nghĩa |
|---|---|---|
| Metric đánh giá tổng | OEC | Metric chính quyết định thành công của thí nghiệm |
| Metric bảo vệ | guardrail metric | Metric không được xấu đi quá ngưỡng |
| Lệch tỉ lệ mẫu | SRM | Tỉ lệ user thực tế giữa các nhóm lệch so với cấu hình |
| Exposure | exposure | Lúc user thực sự thấy biến thể của thí nghiệm |
| Interleaving | interleaving | Trộn kết quả hai ranker vào một danh sách để so trên cùng user |
| SLI / SLO | SLI / SLO | Chỉ số mức dịch vụ / mục tiêu cho chỉ số đó |
| Error budget | error budget | 100% − SLO; phần lỗi được phép trong cửa sổ thời gian |
