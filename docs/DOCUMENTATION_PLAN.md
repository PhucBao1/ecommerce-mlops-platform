# Kế hoạch tài liệu — học cách các công ty lớn viết tài liệu

> Ngày lập: 12/12/2026 · Trạng thái: Draft · Đi kèm `docs/architecture/ARCHITECTURE_V2.md`
> **Câu hỏi của tài liệu này:** ngoài những gì đã viết, dự án còn cần những tài liệu nào, mỗi loại viết theo mẫu nào, và viết theo thứ tự nào. Câu trả lời dựa trên cách Google, Amazon, AWS, Uber, Spotify, Microsoft và các khung phổ biến (C4, arc42, Diátaxis) làm.
> Mức đọc ghi ở bảng nguồn: 📗 đọc trọn · 📘 đọc một phần. Mã `[D#]` bấm được.

---

## Mục lục
0. [Tóm tắt](#0-tóm-tắt)
1. [Các công ty lớn viết những tài liệu gì](#1-các-công-ty-lớn-viết-những-tài-liệu-gì)
2. [Đối chiếu với tài liệu dự án đang có](#2-đối-chiếu-với-tài-liệu-dự-án-đang-có)
3. [Danh mục tài liệu cần viết](#3-danh-mục-tài-liệu-cần-viết)
4. [Mẫu (template) cho từng loại](#4-mẫu-template-cho-từng-loại)
5. [Quy trình khi chỉ có một người làm](#5-quy-trình-khi-chỉ-có-một-người-làm)
6. [Thứ tự viết](#6-thứ-tự-viết)
7. [Cách lưu và trình bày](#7-cách-lưu-và-trình-bày)
8. [Giới hạn](#8-giới-hạn)
9. [Nguồn](#9-nguồn)

---

## 0. Tóm tắt

- Các công ty lớn không có "một tài liệu thiết kế" mà có **một bộ tài liệu theo vòng đời**: ý tưởng → thiết kế → xây → ra mắt → vận hành → học từ sự cố.
- Phần lõi giống nhau ở mọi nơi: **bối cảnh, mục tiêu và phi mục tiêu, giải pháp, phương án đã cân nhắc, rủi ro, kế hoạch triển khai** [D1](https://www.industrialempathy.com/posts/design-docs-at-google/), [D5](https://blog.pragmaticengineer.com/rfcs-and-design-docs/).
- Hai điều được nhấn mạnh nhiều nhất: ghi lại **đánh đổi và phương án đã loại** [D1](https://www.industrialempathy.com/posts/design-docs-at-google/), và **ngắn** — PR/FAQ của Amazon: phần press release dưới 1 trang, FAQ tối đa 5 trang [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes).
- Dự án hiện **mạnh ở tài liệu nghiên cứu và kiến trúc**, nhưng **thiếu gần hết** tài liệu sản phẩm cho từng tính năng (PR/FAQ, PRD), quyết định (ADR), chuẩn API, bảo mật (threat model), ra mắt (launch checklist), vận hành (SLO, runbook) và tài liệu cho người dùng repo (getting started, how-to).

---

## 1. Các công ty lớn viết những tài liệu gì

### 1.1 Giai đoạn ý tưởng / sản phẩm

**PR/FAQ — Amazon "Working Backwards"** [D2](https://aws.amazon.com/executive-insights/content/amazon-two-pizza-team/), [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes)
- Viết **từ góc nhìn tương lai**, như thông cáo báo chí ngày ra mắt, trước khi có ngân sách hay code.
- Phần PR: vài đoạn, **luôn dưới 1 trang**. Phần FAQ: **tối đa 5 trang**, gồm chi tiết trải nghiệm khách hàng và đánh giá chi phí, độ khó để xây [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes).
- Phép thử: lãnh đạo hỏi "so what?" — sản phẩm phải tốt hơn rõ rệt (nhanh hơn, dễ hơn, rẻ hơn) hoặc thay đổi hẳn trải nghiệm [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes).
- Họp duyệt: mọi người **đọc im lặng** đầu buổi; người cấp cao nói sau cùng để không chi phối; sau đó góp ý **từng dòng**. Thường qua 10+ bản nháp [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes).

**Các loại văn bản khác của Amazon** [D2](https://aws.amazon.com/executive-insights/content/amazon-two-pizza-team/)
| Văn bản | Dùng khi |
|---|---|
| Decision narrative | Trình bày vấn đề khách hàng, phân tích, quyết định đề xuất, phương án khác, rủi ro/lợi ích từng hướng |
| Operational readiness review | **Bắt buộc trước khi ra mắt** service mới: kiến trúc, chất lượng phát hành, quy trình, xử lý sự cố |
| Correction of Errors (COE) | Sau khi service gây ảnh hưởng xấu tới khách: chuyện gì xảy ra, nguyên nhân gốc, bước phòng ngừa; lưu trong cơ sở dữ liệu tra cứu được |
| Operational business review | Định kỳ tuần/tháng/quý: metric chính, xu hướng, rủi ro, cơ hội |

**PRD — Atlassian** [D13](https://www.atlassian.com/agile/product-management/requirements)
- Gồm: thông tin dự án (người tham gia, trạng thái, mốc phát hành), mục tiêu, bối cảnh và mức độ phù hợp chiến lược, **giả định**, user story, tương tác và thiết kế (link wireframe), **câu hỏi còn mở**, **những gì không làm**.
- Giữ gọn: dùng link thay vì viết dài, cập nhật khi học thêm, để chi tiết triển khai cho đội phát triển.

### 1.2 Giai đoạn thiết kế

**Design doc — Google** [D1](https://www.industrialempathy.com/posts/design-docs-at-google/)
- Không có mẫu cứng. Phần thường có: **bối cảnh và phạm vi**; **mục tiêu và phi mục tiêu** (phi mục tiêu là thứ *có thể* là mục tiêu nhưng cố ý loại); **thiết kế** (sơ đồ bối cảnh hệ thống, API phác thảo, lưu trữ dữ liệu, mức ràng buộc); **phương án đã cân nhắc** — được coi là một trong những phần quan trọng nhất; **vấn đề xuyên suốt** (bảo mật, quyền riêng tư, khả năng quan sát).
- Độ dài: 10–20 trang cho dự án lớn; **mini design doc 1–3 trang** cho cải tiến nhỏ.
- **Khi không nên viết:** nếu tài liệu chỉ là hướng dẫn triển khai, không có đánh đổi hay phương án khác, thì nên viết code luôn.
- Vòng đời: soạn và sửa nhanh → duyệt (nhẹ hoặc họp chính thức) → triển khai và cập nhật (thay đổi lớn ghi thành tài liệu bổ sung có link) → đọc lại sau 1–2 năm xem đúng sai ở đâu.
- Gợi ý quyết định: viết khi trả lời "có" cho từ 3 trong 5 câu hỏi (thiết kế còn mơ hồ, cần người giàu kinh nghiệm góp ý, gây tranh cãi, dễ bỏ sót vấn đề xuyên suốt, cần tài liệu cho hệ thống cũ).

**RFC — Uber, HashiCorp, Sourcegraph, Spotify…** [D5](https://blog.pragmaticengineer.com/rfcs-and-design-docs/)
- Phần chung: bối cảnh, vấn đề/mục tiêu, đề xuất, **phương án bị loại**, rủi ro, kiểm thử và triển khai, câu hỏi mở.
- Uber từng có **mẫu riêng cho service** (SLA, phụ thuộc, load test, rollout) và **cho mobile** (UI/UX, mạng, analytics, khả năng tiếp cận); ghi người duyệt ở đầu RFC.
- Viết khi: dự án không tầm thường, thay đổi API, quyết định ảnh hưởng nhiều đội.

**ADR — AWS Prescriptive Guidance** [D4](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html)
- Ghi một quyết định kiến trúc quan trọng: **bối cảnh, quyết định, hệ quả**; tập trung vào **vì sao**, không phải làm thế nào.
- Trạng thái: Proposed → Accepted / Rejected → Superseded. **ADR đã chấp nhận không sửa**; muốn đổi thì viết ADR mới thay thế. Bị từ chối thì ghi lý do để khỏi tranh luận lại.
- Viết cho: cấu trúc (pattern), yêu cầu phi chức năng, phụ thuộc, interface/API, kỹ thuật xây dựng (thư viện, framework, công cụ).
- Dùng ADR làm căn cứ khi review code: thay đổi vi phạm ADR thì phải sửa code hoặc viết ADR mới.

**Tài liệu kiến trúc — arc42** [D8](https://arc42.org/overview) và **sơ đồ — C4** [D7](https://c4model.com/diagrams)
- arc42 có 12 phần: mục tiêu & yêu cầu chất lượng, ràng buộc, bối cảnh & phạm vi, chiến lược giải pháp, khối xây dựng, runtime, triển khai, khái niệm xuyên suốt, quyết định, yêu cầu chất lượng, rủi ro & nợ kỹ thuật, **thuật ngữ**. Có thể chỉ dùng phần cần thiết, hoặc bản "canvas" một trang.
- C4: 4 mức sơ đồ (bối cảnh hệ thống, container, component, code). **Không cần cả 4**; theo trang chủ C4, sơ đồ bối cảnh và container là đủ cho phần lớn đội phát triển.

**Chuẩn API — Google AIP** [D11](https://google.aip.dev/1)
- Google giữ bộ hướng dẫn thiết kế API ngắn gọn dạng file Markdown trong GitHub, là nguồn sự thật cho tài liệu API.
- Chủ đề: thiết kế hướng tài nguyên, phương thức chuẩn (Get/List/Create/Update/Delete), đặt tên, phân trang, lỗi, tương thích ngược, phiên bản.

**Threat model — Microsoft STRIDE** [D10](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats)
- Đặt câu hỏi theo 6 loại mối đe dọa: giả mạo danh tính, sửa trái phép dữ liệu, chối bỏ hành động, lộ thông tin, từ chối dịch vụ, leo thang đặc quyền.
- Mục đích: tìm và xử lý vấn đề bảo mật **sớm**, khi còn rẻ; công cụ thiết kế cho người không chuyên bảo mật.

### 1.3 Giai đoạn xây — tài liệu cho người dùng repo

**Docs-like-code — Spotify Backstage TechDocs** [D12](https://backstage.io/docs/features/techdocs/): tài liệu viết bằng Markdown **trong cùng repo với code**, tự sinh trang tài liệu cho từng service; Spotify có hơn 5.000 trang tài liệu theo cách này.

**Diátaxis** [D9](https://diataxis.fr/start-here/): chia tài liệu cho người dùng thành 4 loại không trộn lẫn:
| Loại | Phục vụ | Ví dụ trong dự án |
|---|---|---|
| Tutorial | Học bằng cách làm | "Chạy lát cắt 1 trên máy bạn trong 15 phút" |
| How-to | Hoàn thành việc cụ thể | "Thêm một event mới", "Thêm một service mới" |
| Reference | Tra cứu sự thật | OpenAPI, biến môi trường, lệnh Makefile, schema event |
| Explanation | Hiểu "vì sao" | Kiến trúc, các file research |

Bắt đầu nhỏ: chọn một tài liệu, sửa một điểm, lặp lại [D9](https://diataxis.fr/start-here/).

### 1.4 Giai đoạn ra mắt

**Launch checklist — Google SRE** [D6](https://sre.google/sre-book/reliable-product-launches/)
- Mỗi câu hỏi trong checklist phải có lý do, lý tưởng là từ một sự cố ra mắt trong quá khứ; checklist được cắt tỉa liên tục.
- Nhóm câu hỏi: kiến trúc & phụ thuộc, tích hợp, **năng lực tải**, **chế độ lỗi** (điểm hỏng đơn lẻ, deadline request, giảm tải khi quá tải), hành vi client (backoff lũy thừa, jitter), quy trình & tự động hóa, quy trình phát triển, phụ thuộc bên ngoài, **kế hoạch rollout** (mỗi bước có người phụ trách, rủi ro, phương án dự phòng).
- Kỹ thuật: rollout dần (canary), **feature flag** (thường bắt đầu 1–10%), load test là bắt buộc với phần lớn lần ra mắt.

### 1.5 Giai đoạn vận hành và học từ sự cố

**SLO document — Google SRE Workbook** [D14](https://sre.google/workbook/slo-document/): bảng đầu (trạng thái, tác giả, người duyệt, ngày xem lại) → tổng quan service → **SLI, cách đo, mục tiêu** → lý do chọn mục tiêu → error budget → làm rõ và lưu ý.

**Postmortem — Google SRE** [D15](https://sre.google/sre-book/postmortem-culture/)
- Viết khi: người dùng bị ảnh hưởng quá ngưỡng, mất dữ liệu, phải can thiệp tay (rollback), xử lý quá lâu, giám sát không phát hiện. **Đặt tiêu chí trước khi có sự cố.**
- **Không đổ lỗi:** tập trung vào nguyên nhân hệ thống, giả định mọi người hành động thiện chí với thông tin họ có.
- Gồm: diễn biến, tác động, hành động khắc phục, nguyên nhân gốc, việc cần làm để không lặp lại. Postmortem không được duyệt "coi như chưa từng tồn tại".

---

## 2. Đối chiếu với tài liệu dự án đang có

| Tài liệu đang có | Tương đương với loại nào | Còn thiếu so với chuẩn |
|---|---|---|
| `PROBLEM_FRAMING.md` | Explanation + khung design doc | — |
| `PRODUCT_RESEARCH.md`, `PRODUCT_RESEARCH_2.md` | Bối cảnh/nghiên cứu (đầu vào cho PR/FAQ, PRD) | Chưa chuyển thành PR/FAQ, PRD cho từng tính năng |
| `REFACTOR_PLAN.md` | Kế hoạch kỹ thuật (gần với RFC) | Thiếu phần "phương án bị loại" rõ ràng |
| `docs/architecture/ARCHITECTURE_V2.md` | Gần với arc42 rút gọn | Thiếu yêu cầu chất lượng, rủi ro & nợ kỹ thuật, thuật ngữ; sơ đồ chưa tách theo C4 (context, container); 7 quyết định mới ở dạng bảng, chưa thành ADR |
| `README.md` | Trộn tutorial + explanation + reference | Nên tách theo Diátaxis |
| Comment "Bug thật" trong code | Nguyên liệu cho ADR/postmortem | Chưa thành tài liệu |

**Hoàn toàn chưa có:** PR/FAQ, PRD, ADR, chuẩn API, chuẩn event, thuật ngữ, threat model, chiến lược kiểm thử, launch checklist, SLO, runbook, mẫu postmortem, getting started, how-to.

---

## 3. Danh mục tài liệu cần viết

**Ưu tiên:** 🔴 trước lát cắt 0 · 🟠 trong lát cắt tương ứng · 🟢 khi cần.

### 3.1 Sản phẩm — `docs/product/`
| Tài liệu | Loại | Ưu tiên | Ghi chú |
|---|---|---|---|
| `PRFAQ_storefront.md`, `PRFAQ_seller.md`, `PRFAQ_ops.md` | PR/FAQ [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes) | 🔴 | Mỗi mặt tiền một bản; PR < 1 trang |
| `PERSONAS.md` | Persona & hành trình | 🔴 | Người mua, người bán, vận hành |
| `ROADMAP.md` | Lộ trình | 🔴 | Từ 6 lát cắt của ARCHITECTURE_V2 |
| `TRACKING_PLAN.md` | Kế hoạch event | 🔴 | Đã phác ở ARCHITECTURE_V2 mục 11 |
| `prd/<feature>.md` | PRD [D13](https://www.atlassian.com/agile/product-management/requirements) | 🟠 | Một PRD cho mỗi tính năng lớn: search, checkout, agent v2, seller center… |

### 3.2 Kiến trúc & chuẩn — `docs/architecture/`
| Tài liệu | Loại | Ưu tiên | Ghi chú |
|---|---|---|---|
| `ARCHITECTURE_V2.md` (bổ sung) | arc42 rút gọn [D8](https://arc42.org/overview) + C4 [D7](https://c4model.com/diagrams) | 🔴 | Thêm: sơ đồ C4 context + container, yêu cầu chất lượng, rủi ro & nợ kỹ thuật |
| `adr/0001-…md` → `0007-…md` | ADR [D4](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html) | 🔴 | 7 quyết định mở ở mục 21 của ARCHITECTURE_V2 + các quyết định đã chốt (Next.js, FastAPI, Compose→k8s, thanh toán giả lập) |
| `API_GUIDELINES.md` | Chuẩn API (theo tinh thần AIP) [D11](https://google.aip.dev/1) | 🔴 | Đặt tên tài nguyên, phương thức chuẩn, phân trang, lỗi, idempotency, phiên bản |
| `EVENT_GUIDELINES.md` | Chuẩn event | 🔴 | Envelope, đặt tên topic, tiến hóa schema, outbox |
| `GLOSSARY.md` | Thuật ngữ (arc42 §12) [D8](https://arc42.org/overview) | 🔴 | Việt–Anh: đơn hàng/order, giữ hàng/reservation, mandate, chế độ ủy quyền… |

### 3.3 Thiết kế tính năng — `docs/design/`
Theo mẫu design doc ở mục 4.3 (Google [D1](https://www.industrialempathy.com/posts/design-docs-at-google/) + 4 lớp backend/frontend/UI-UX/infra). Viết **mini design doc** cho phần nhỏ.

| Lát cắt | Design doc |
|---|---|
| 0 | `identity-and-auth`, `llm-gateway`, `event-platform` (envelope, outbox, consumer idempotent), `experiment-service`, `frontend-foundation`, `compose-and-gateway` |
| 1 | `catalog`, `search-hybrid`, `cart-order-checkout`, `payment-sim`, `review`, `tracking-ingest`, `data-foundation` |
| 2 | `agent-v2` (tool, token ủy quyền, chế độ, mandate, stream UI), `agent-eval`, `notification` |
| 3 | `seller-center`, `catalog-enrichment`, `forecast-uplift`, `seller-agent` |
| 4 | `fraud-review-moderation`, `experiment-dashboard`, `data-agent` |
| 5 | `agentic-commerce-api`, `payment-sandbox`, `k8s-migration` |

### 3.4 UI/UX — `docs/ui/`
| Tài liệu | Ưu tiên |
|---|---|
| `DESIGN_SYSTEM.md` + mockup trực quan | 🔴 |
| `wireframes/<slice>.md` (link tới mockup) | 🟠 |
| `UX_PRINCIPLES_AGENT.md` (từ PRODUCT_RESEARCH_2 mục 11) | 🟠 |

### 3.5 Bảo mật — `docs/security/`
| Tài liệu | Loại | Ưu tiên |
|---|---|---|
| `THREAT_MODEL_checkout.md`, `THREAT_MODEL_agent.md` | STRIDE [D10](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats) | 🟠 (trước khi agent được hành động) |
| `DATA_PRIVACY.md` | Dữ liệu cá nhân, lưu trữ, xóa; tra cứu quy định Việt Nam | 🟠 |
| `SECRETS_AND_ACCESS.md` | Secret, vai trò, quyền | 🟠 |

### 3.6 Chất lượng — `docs/quality/`
| Tài liệu | Ưu tiên |
|---|---|
| `TEST_STRATEGY.md` (từ ARCHITECTURE_V2 mục 18) | 🔴 |
| `EVAL_PLAN.md` (recsys/search offline, agent pass^k, LLM-judge hiệu chỉnh) | 🟠 |

### 3.7 Vận hành — `docs/operations/`
| Tài liệu | Loại | Ưu tiên |
|---|---|---|
| `LAUNCH_CHECKLIST.md` | Rút gọn từ Google SRE [D6](https://sre.google/sre-book/reliable-product-launches/) + Amazon ORR [D2](https://aws.amazon.com/executive-insights/content/amazon-two-pizza-team/) | 🟠 (cuối mỗi lát cắt) |
| `slo/<service>.md` | SLO doc [D14](https://sre.google/workbook/slo-document/) | 🟠 (checkout, search, agent) |
| `RUNBOOKS.md` | Runbook | 🟠 |
| `POSTMORTEM_TEMPLATE.md` + `postmortems/` | Postmortem [D15](https://sre.google/sre-book/postmortem-culture/) / COE [D2](https://aws.amazon.com/executive-insights/content/amazon-two-pizza-team/) | 🟢 (tiêu chí viết sẵn ngay) |
| `COST.md` | Chi phí cloud + LLM, chính sách bật/tắt | 🟢 |

### 3.8 Cho người dùng repo (Diátaxis [D9](https://diataxis.fr/start-here/)) — `docs/` + `README.md`
| Tài liệu | Loại | Ưu tiên |
|---|---|---|
| `README.md` (viết lại) | Trang đầu: bài toán, demo, kiến trúc, link | 🟠 (sau lát cắt 1) |
| `docs/tutorials/getting-started.md` | Tutorial | 🔴 |
| `docs/how-to/*.md` (thêm service, thêm event, chạy eval, thêm thí nghiệm) | How-to | 🟠 |
| `docs/reference/*` (OpenAPI sinh tự động, env vars, Makefile, schema event) | Reference | 🟠 |
| `CONTRIBUTING.md` | Quy ước code, commit, review | 🟢 |

---

## 4. Mẫu (template) cho từng loại

Các mẫu dưới đây là bản rút gọn để một người dùng được; khi dùng nên tách ra `docs/templates/`.

### 4.1 PR/FAQ (theo Amazon [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes))
```md
# PR/FAQ: <tên sản phẩm/tính năng>
Trạng thái: Draft | Ngày: | Bản nháp số:

## Press release (< 1 trang, viết như ngày ra mắt)
Tiêu đề · Phụ đề (ai được lợi, lợi gì)
Đoạn 1: tóm tắt ra mắt · Đoạn 2: vấn đề khách hàng · Đoạn 3: giải pháp
Trích lời (người dùng giả định) · Cách bắt đầu dùng

## FAQ (≤ 5 trang)
### Khách hàng hỏi
- ... (giá, cách dùng, khác gì cách cũ, an toàn không)
### Nội bộ hỏi
- "So what?" — tốt hơn rõ rệt ở điểm nào?
- Đo thành công bằng gì? Baseline là gì?
- Chi phí, độ khó, phụ thuộc, rủi ro lớn nhất?
- Không làm gì (phi mục tiêu)?
```

### 4.2 PRD (theo Atlassian [D13](https://www.atlassian.com/agile/product-management/requirements))
```md
# PRD: <tính năng>
| Người tham gia | Trạng thái | Mốc phát hành | Link PR/FAQ | Link design doc |
## Mục tiêu & metric thành công (OEC, guardrail — theo PRODUCT_RESEARCH_2)
## Bối cảnh & phù hợp chiến lược
## Giả định
## User story (kèm tiêu chí chấp nhận)
## Thiết kế tương tác (link wireframe/mockup)
## Câu hỏi còn mở (bảng: câu hỏi | người trả lời | hạn)
## Không làm
```

### 4.3 Design doc (Google [D1](https://www.industrialempathy.com/posts/design-docs-at-google/) + 4 lớp của dự án)
```md
# Design doc: <tên>
| Tác giả | Trạng thái (Draft/Review/Approved/Implemented) | Người duyệt | Ngày | Link PRD |
## 1. Bối cảnh & phạm vi
## 2. Mục tiêu / Phi mục tiêu
## 3. Thiết kế
### 3.1 Tổng quan (sơ đồ C4 container hoặc sequence)
### 3.2 Backend: API (phác thảo, link OpenAPI), dữ liệu, event
### 3.3 Frontend: màn hình, component, trạng thái, gọi API, tracking
### 3.4 UI/UX: luồng người dùng, ca biên
### 3.5 ML/AI (nếu có): baseline, model, đánh giá
### 3.6 Hạ tầng: triển khai, scale, chi phí
## 4. Phương án đã cân nhắc (và vì sao loại)
## 5. Vấn đề xuyên suốt: bảo mật, quyền riêng tư, quan sát, kiểm thử
## 6. Rollout & đo lường (feature flag, quy tắc ship)
## 7. Rủi ro & câu hỏi mở
## 8. Danh sách task (kèm tiêu chí hoàn thành)
```

### 4.4 ADR (AWS [D4](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html))
```md
# ADR-000N: <quyết định ngắn gọn>
Trạng thái: Proposed | Accepted | Rejected | Superseded by ADR-XXXX
Ngày chấp nhận: | Phiên bản: | Liên quan: <link design doc>
## Bối cảnh (vấn đề, ràng buộc, yêu cầu phi chức năng liên quan)
## Các phương án (mỗi phương án: ưu, nhược)
## Quyết định (và VÌ SAO)
## Hệ quả (tốt, xấu, việc phải làm thêm)
## Lý do từ chối (nếu Rejected)
```

### 4.5 SLO (Google SRE Workbook [D14](https://sre.google/workbook/slo-document/))
```md
# SLO: <service>
| Trạng thái | Tác giả | Người duyệt | Ngày | Ngày xem lại |
## Tổng quan service
## SLI & SLO (bảng: loại | định nghĩa SLI | cách đo | mục tiêu | cửa sổ thời gian)
## Lý do chọn mục tiêu
## Error budget & chính sách khi hết budget
## Làm rõ & lưu ý (cái gì không tính là lỗi…)
```

### 4.6 Launch checklist (rút gọn từ Google SRE [D6](https://sre.google/sre-book/reliable-product-launches/) + Amazon ORR [D2](https://aws.amazon.com/executive-insights/content/amazon-two-pizza-team/))
```md
# Launch checklist: <lát cắt / tính năng>
- [ ] Luồng request từ người dùng tới backend đã vẽ; tách request người dùng và nền
- [ ] Ước lượng tải + load test đạt mục tiêu
- [ ] Điểm hỏng đơn lẻ đã liệt kê; có timeout, retry có backoff + jitter, giảm tải khi quá tải
- [ ] Phụ thuộc bên ngoài (LLM API, cổng thanh toán) có fallback
- [ ] Feature flag + kế hoạch rollout (1% → 10% → 100%), mỗi bước có người phụ trách và cách lùi
- [ ] Dashboard, cảnh báo, SLO đã có
- [ ] Runbook cho các lỗi dự đoán được
- [ ] Threat model đã duyệt (nếu chạm tiền/dữ liệu cá nhân/agent)
- [ ] Tracking event đã kiểm tra trong môi trường dev
- [ ] Mọi cấu hình nằm trong git; build và release tự động
```

### 4.7 Postmortem (Google SRE [D15](https://sre.google/sre-book/postmortem-culture/))
```md
# Postmortem: <tiêu đề> (không đổ lỗi)
| Ngày | Tác giả | Mức độ | Trạng thái (Draft/Reviewed) |
## Tóm tắt
## Tác động (ai, bao nhiêu, bao lâu)
## Diễn biến theo thời gian
## Nguyên nhân gốc & yếu tố góp phần
## Điều gì tốt / chưa tốt / may mắn
## Việc cần làm (bảng: việc | loại phòng ngừa/phát hiện/giảm thiểu | người | hạn | trạng thái)
```
**Tiêu chí viết (đặt trước):** người dùng bị ảnh hưởng quá ngưỡng SLO; mất dữ liệu; phải rollback tay; giám sát không phát hiện [D15](https://sre.google/sre-book/postmortem-culture/).

### 4.8 Threat model (STRIDE [D10](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats))
```md
# Threat model: <luồng>
## Sơ đồ luồng dữ liệu & ranh giới tin cậy
## Tài sản cần bảo vệ (tiền, đơn hàng, dữ liệu cá nhân, token agent…)
## Bảng mối đe dọa
| Thành phần | S | T | R | I | D | E | Mô tả | Biện pháp | Trạng thái |
## Rủi ro chấp nhận (và vì sao)
```

### 4.9 Runbook
```md
# Runbook: <cảnh báo / sự cố>
Triệu chứng · Ảnh hưởng · Cách xác nhận (lệnh, dashboard) · Cách xử lý từng bước · Khi nào leo thang · Link postmortem liên quan
```

---

## 5. Quy trình khi chỉ có một người làm

Các công ty lớn có người duyệt; dự án này chỉ có bạn. Cách thích nghi:

| Thực hành của công ty | Cách làm một mình |
|---|---|
| Đọc im lặng rồi góp ý từng dòng (Amazon [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes)) | Viết xong để qua một ngày rồi đọc lại; tự trả lời câu "so what?" |
| Duyệt nhiều vòng (Google [D1](https://www.industrialempathy.com/posts/design-docs-at-google/)) | Dùng checklist ở mục 4 làm "người duyệt"; nhờ AI phản biện theo checklist, nhưng quyết định là của bạn |
| ADR bất biến (AWS [D4](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html)) | Đổi ý thì viết ADR mới, không sửa ADR cũ — để sau này thấy được vì sao đã đổi |
| Không viết khi không có đánh đổi (Google [D1](https://www.industrialempathy.com/posts/design-docs-at-google/)) | Phần nào chỉ là "cách làm" thì ghi vào task và code luôn |
| Đọc lại sau 1–2 năm (Google [D1](https://www.industrialempathy.com/posts/design-docs-at-google/)) | Cuối mỗi lát cắt, mở design doc ra ghi "đúng/sai ở đâu" |
| Tiêu chí postmortem đặt trước (Google [D15](https://sre.google/sre-book/postmortem-culture/)) | Ghi sẵn trong `POSTMORTEM_TEMPLATE.md` |

---

## 6. Thứ tự viết

| Bước | Tài liệu | Lý do |
|---|---|---|
| 1 | `GLOSSARY.md`, `API_GUIDELINES.md`, `EVENT_GUIDELINES.md` | Mọi tài liệu sau dùng chung thuật ngữ và chuẩn |
| 2 | ADR cho các quyết định đã chốt (Next.js, FastAPI, Compose→k8s, thanh toán giả lập) | Ghi lại lý do khi còn nhớ rõ |
| 3 | PR/FAQ cho 3 mặt tiền + `PERSONAS.md` + `ROADMAP.md` | Chốt "vì ai, vì sao" trước khi thiết kế chi tiết |
| 4 | Bổ sung `ARCHITECTURE_V2.md` (C4, yêu cầu chất lượng, rủi ro) | Hoàn thiện bản đồ |
| 5 | ADR cho 7 quyết định mở (kèm research: IdP, proxy, LLM gateway…) | Cần trước design doc lát cắt 0 |
| 6 | `TEST_STRATEGY.md`, `TRACKING_PLAN.md`, `DESIGN_SYSTEM.md`, `getting-started.md` | Nền cho lát cắt 0 |
| 7 | Design doc lát cắt 0 | Bắt đầu xây |
| 8 | Theo từng lát cắt: PRD → design doc → threat model (nếu cần) → launch checklist → SLO/runbook | Lặp lại cho mỗi lát |

---

## 7. Cách lưu và trình bày

- **Docs-like-code:** mọi tài liệu là Markdown trong repo, cạnh code, review cùng PR [D12](https://backstage.io/docs/features/techdocs/).
- Sơ đồ dạng code (Mermaid) để sửa được và diff được; theo C4, chỉ cần sơ đồ bối cảnh và container cho phần lớn trường hợp [D7](https://c4model.com/diagrams).
- Tùy chọn: dựng trang tài liệu bằng MkDocs (Backstage TechDocs dùng hệ sinh thái MkDocs [D12](https://backstage.io/docs/features/techdocs/)) và deploy lên GitHub Pages.
- Đánh số: `adr/0001-...`, `postmortems/2026-12-20-...`.
- Mỗi tài liệu có bảng đầu: trạng thái, tác giả, ngày, ngày xem lại.

---

## 8. Giới hạn

- C4: tôi chỉ đọc trang chủ và trang tổng quan sơ đồ, chưa đọc trang chi tiết từng mức (📘) [D7](https://c4model.com/diagrams).
- Diátaxis: đọc trang "Start here" (ngắn); chưa đọc trang hướng dẫn áp dụng chi tiết [D9](https://diataxis.fr/start-here/).
- Mẫu RFC của Uber và các công ty khác lấy qua bài tổng hợp của The Pragmatic Engineer, không phải tài liệu gốc của từng công ty [D5](https://blog.pragmaticengineer.com/rfcs-and-design-docs/).
- Chính sách error budget mẫu của Google chưa đọc (trang SLO chỉ link sang) [D14](https://sre.google/workbook/slo-document/).
- Các mẫu ở mục 4 là bản tôi rút gọn từ nguồn cho phù hợp một người làm, không phải bản nguyên gốc.

---

## 9. Nguồn

| Mã | Nguồn | Mức đọc |
|---|---|---|
| [D1](https://www.industrialempathy.com/posts/design-docs-at-google/) | Malte Ubl — *Design Docs at Google* (06/07/2020). <https://www.industrialempathy.com/posts/design-docs-at-google/> | 📗 |
| [D2](https://aws.amazon.com/executive-insights/content/amazon-two-pizza-team/) | AWS Executive Insights — *Amazon's two-pizza teams* (các loại văn bản: PR/FAQ, operational readiness review, COE, decision narrative, business review). <https://aws.amazon.com/executive-insights/content/amazon-two-pizza-team/> | 📗 |
| [D3](https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes) | About Amazon — *An insider look at Amazon's culture and processes* (trích sách *Working Backwards*, Bryar & Carr, 09/02/2021). <https://www.aboutamazon.com/news/workplace/an-insider-look-at-amazons-culture-and-processes> | 📗 |
| [D4](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html) | AWS Prescriptive Guidance — *ADR process*. <https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html> | 📗 |
| [D5](https://blog.pragmaticengineer.com/rfcs-and-design-docs/) | Gergely Orosz, The Pragmatic Engineer — *Companies Using RFCs or Design Docs and Examples of These* (2022, cập nhật 2024). <https://blog.pragmaticengineer.com/rfcs-and-design-docs/> | 📗 |
| [D6](https://sre.google/sre-book/reliable-product-launches/) | Google SRE Book — Chapter 27, *Reliable Product Launches at Scale*. <https://sre.google/sre-book/reliable-product-launches/> | 📗 |
| [D7](https://c4model.com/diagrams) | Simon Brown — *The C4 model* (trang chủ và trang sơ đồ). <https://c4model.com/diagrams> | 📘 |
| [D8](https://arc42.org/overview) | arc42 — *Overview* (12 phần). <https://arc42.org/overview> | 📗 |
| [D9](https://diataxis.fr/start-here/) | Daniele Procida — *Diátaxis: Start here*. <https://diataxis.fr/start-here/> | 📗 |
| [D10](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats) | Microsoft Learn — *Threat Modeling Tool threats (STRIDE)*. <https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats> | 📗 |
| [D11](https://google.aip.dev/1) | Google — *AIP-1: AIP Purpose and Guidelines*. <https://google.aip.dev/1> | 📗 |
| [D12](https://backstage.io/docs/features/techdocs/) | Backstage — *TechDocs* (Spotify docs-like-code). <https://backstage.io/docs/features/techdocs/> | 📗 |
| [D13](https://www.atlassian.com/agile/product-management/requirements) | Atlassian — *Product requirements document*. <https://www.atlassian.com/agile/product-management/requirements> | 📗 |
| [D14](https://sre.google/workbook/slo-document/) | Google SRE Workbook — Appendix A, *Example SLO Document*. <https://sre.google/workbook/slo-document/> | 📗 |
| [D15](https://sre.google/sre-book/postmortem-culture/) | Google SRE Book — *Postmortem Culture: Learning from Failure*. <https://sre.google/sre-book/postmortem-culture/> | 📗 |
