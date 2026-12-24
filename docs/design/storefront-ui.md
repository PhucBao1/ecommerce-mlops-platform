# Design doc: storefront-ui

Trạng thái: Implemented một phần (tìm → mua → đơn xong; gợi ý và viết đánh giá ở chặng sau) · Ngày: 12/12/2026 · Lát cắt: 1 · Service: storefront (Next.js)
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [frontend-foundation](frontend-foundation.md), [DESIGN_SYSTEM](../ui/DESIGN_SYSTEM.md), [TRACKING_PLAN](../product/TRACKING_PLAN.md), [PRFAQ_storefront](../product/PRFAQ_storefront.md), [search](search.md), [checkout-saga](checkout-saga.md), [recsys-v2](recsys-v2.md), [review](review.md)

## 1. Bối cảnh và phạm vi
Khung app có từ lát 0. Lát 1 làm các trang mua hàng. Agent panel giữ như lát 0 (chỉ hiển thị chat); thẻ duyệt hành động ở lát 2.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** đi trọn tìm → xem → giỏ → thanh toán → đơn; mọi event TRACKING_PLAN được phát đúng chỗ; đạt SLO trang sản phẩm.
- **Không phải:** ứng dụng di động, nhiều ngôn ngữ, so sánh sản phẩm.

## 3. Sản phẩm (lớp 1)
### 3.1 Trang
| Trang | Nội dung chính | Event |
|---|---|---|
| Trang chủ | Khối `home.for_you`, danh mục nổi bật | `track.page.viewed.v1`, `track.recommendation.impressed.v1`, `track.recommendation.clicked.v1` |
| Kết quả tìm kiếm / danh mục | Lọc (giá, brand, danh mục, còn hàng), sắp xếp, phân trang | `track.search.submitted.v1`, `track.search_result.clicked.v1` |
| Chi tiết sản phẩm | Ảnh, giá, thuộc tính, tồn kho ("còn hàng"/"sắp hết"), review, `pdp.similar`; nội dung sản phẩm tiếng Anh, giao diện tiếng Việt (ADR-0015) | `track.product.viewed.v1`, `track.cart_item.added.v1` |
| Giỏ hàng | Dòng sản phẩm, đổi số lượng, `cart.complements`, tổng tiền | `track.cart_item.removed.v1`, `track.checkout.started.v1` |
| Checkout | **Một trang tuyến tính**: địa chỉ → phương thức (giả lập/COD) → xem lại → Đặt hàng | — (đơn lấy từ event server) |
| Kết quả đơn, Đơn của tôi | Trạng thái, lịch sử | — |

### 3.2 Nguyên tắc checkout (theo Baymard)
Baymard Institute nghiên cứu khả dụng checkout lâu năm; họ thấy thiết kế và luồng checkout thường là nguyên nhân duy nhất khiến người dùng bỏ giỏ, và tỉ lệ bỏ giỏ trung bình khoảng 70% ([Baymard](https://baymard.com/research-articles/current-state-of-checkout-ux) 📘). Từ đó:
- **Luồng tuyến tính, đoán trước được** — Baymard ghi nhận luồng không tuyến tính làm người dùng bối rối ([Baymard checkout guide](https://baymard.com/blog/checkout-flow-ux-optimization) 📘).
- Ít trường nhất có thể: lát 1 chỉ có họ tên, SĐT, địa chỉ một dòng + tỉnh/thành.
- Lỗi nhập hiện ngay tại trường, giữ dữ liệu đã nhập khi lỗi.
- Hiện tổng tiền cuối cùng trước nút Đặt hàng; không phí ẩn.

### 3.3 Hiển thị lỗi nghiệp vụ
`OUT_OF_STOCK` (409) → đánh dấu dòng trong giỏ, đề nghị giảm số lượng; thanh toán thất bại → quay về trang đơn với nút "Thanh toán lại" (tạo checkout mới, giỏ được khôi phục).

## 4. Kỹ thuật (lớp 2)
- Server component cho trang chủ, danh mục, PDP (render phía server, cache theo `revalidate` 60 s cho PDP; giá/tồn kho lấy động).
- Route handler (BFF): `/api/cart/*`, `/api/checkout`, `/api/orders/*`, `/api/suggest`, `/api/track`. `Idempotency-Key` do server sinh khi mở trang checkout và form giữ nguyên tới khi rời trang, nên bấm hai lần hay gửi lại vẫn một đơn.
- Giỏ khách: cookie httpOnly `ecom_aid` (ngẫu nhiên 128 bit); BFF gọi cart-order bằng service account `svc-storefront`. Đăng nhập xong thì lần đọc giỏ đầu tiên gộp luôn, nên `/checkout` thấy đủ hàng ngay.
- Trang đơn đang chờ thanh toán tự tải lại mỗi 2 giây, tối đa 1 phút, vì kết quả tới qua event.
- Kết quả tìm kiếm đồng bộ với URL (`?q=&brand=`) để chia sẻ được và back/forward đúng.
- Ảnh: `next/image` với domain được phép; placeholder khi chạy công khai (catalog mục 7).

## 5. ML/AI (lớp 3)
Hiển thị gợi ý và kết quả search theo biến thể thí nghiệm do backend quyết định; frontend không biết biến thể (trừ để log).

## 6. Vận hành (lớp 4)
- E2E Playwright (`frontend/e2e`, `make e2e`): 10 ca trên stack thật, gồm mua thành công, thanh toán lỗi rồi trả lại, gửi trùng, hủy hoàn tiền, COD. Chưa chạy trong CI vì cần cả stack.
- Đo Web Vitals (LCP, INP) gửi về OTel; mục tiêu LCP < 2,5 s trên PDP (*ngưỡng phổ biến, chưa research lại*).

## 7. Bảo mật và quyền riêng tư
CSRF cho route handler ghi (frontend-foundation 4.2); địa chỉ chỉ hiển thị cho chủ đơn; không đưa địa chỉ vào event.

## 8. Phương án đã cân nhắc
- Checkout nhiều bước (mỗi bước một trang): được nếu tuyến tính; một trang đủ cho số trường ít của lát 1.

## 9. Guest checkout (đã quyết 13/12/2026)
Baymard khuyên đặt "mua không cần tài khoản" là lựa chọn nổi bật nhất; nhiều người dùng từ chối tạo tài khoản chỉ để thanh toán ([Baymard](https://baymard.com/blog/current-state-of-checkout-UX) 📘). Kiến trúc hiện tại gắn đơn với `user_id` từ token.
- **Đã quyết cho lát 1 (chủ dự án):** duyệt và thêm giỏ không cần đăng nhập; **checkout cần đăng nhập** (đăng ký nhanh trên Keycloak chỉ cần email + mật khẩu) — giữ thiết kế identity/đơn đơn giản.
- **Ghi rõ đây là đánh đổi ngược với khuyến nghị nghiên cứu**; guest checkout (đơn gắn email + token tra cứu đơn) đưa vào backlog và là ứng viên thí nghiệm A/B đầu tiên trên checkout.
- Giỏ của khách chưa đăng nhập lưu theo `anonymous_id`, gộp vào giỏ user khi đăng nhập.

## 10. Nguồn
[Baymard — Current state of checkout UX](https://baymard.com/research-articles/current-state-of-checkout-ux) 📘 · [Baymard — Checkout UX guide](https://baymard.com/blog/checkout-flow-ux-optimization) 📘 · [Baymard — 10 checkout UX best practices](https://baymard.com/blog/current-state-of-checkout-UX) 📘.
