# Tài liệu dự án

Sắp xếp theo [Diátaxis](https://diataxis.fr/) + nhóm theo vai trò. Kế hoạch tài liệu: [DOCUMENTATION_PLAN.md](DOCUMENTATION_PLAN.md). Kiểm tra tự động: `python scripts/check_docs.py`.

| Nhóm | Tài liệu |
|---|---|
| Bắt đầu | [tutorials/getting-started.md](tutorials/getting-started.md) |
| Sản phẩm | PRD: [0](product/prd/slice-0.md) · [1](product/prd/slice-1.md) · [2](product/prd/slice-2.md) · [3](product/prd/slice-3.md) · [4](product/prd/slice-4.md) · [5](product/prd/slice-5.md) · [PERSONAS](product/PERSONAS.md) · [ROADMAP](product/ROADMAP.md) · [TRACKING_PLAN](product/TRACKING_PLAN.md) · PR/FAQ: [storefront](product/PRFAQ_storefront.md), [seller](product/PRFAQ_seller.md), [ops](product/PRFAQ_ops.md) |
| Kiến trúc | [ARCHITECTURE_V2](architecture/ARCHITECTURE_V2.md) · [GLOSSARY](architecture/GLOSSARY.md) · [API_GUIDELINES](architecture/API_GUIDELINES.md) · [EVENT_GUIDELINES](architecture/EVENT_GUIDELINES.md) · [ADR](architecture/adr/README.md) (mới: [ADR-0012 nguồn dữ liệu](architecture/adr/0012-data-sources-amazon-rees46-vispam.md), [ADR-0013 tiền USD](architecture/adr/0013-money-in-usd.md), [ADR-0014 dữ liệu trên AWS](architecture/adr/0014-data-platform-on-aws.md)) |
| Bảo mật | [DATA_PRIVACY](security/DATA_PRIVACY.md) · [SECRETS_AND_ACCESS](security/SECRETS_AND_ACCESS.md) · [Threat model checkout](security/THREAT_MODEL_checkout.md) · [Threat model agent](security/THREAT_MODEL_agent.md) |
| Chất lượng | [TEST_STRATEGY](quality/TEST_STRATEGY.md) · [EVAL_PLAN](quality/EVAL_PLAN.md) |
| Vận hành | [SLO](operations/slo/SLO.md) · [RUNBOOKS](operations/RUNBOOKS.md) · [LAUNCH_CHECKLIST](operations/LAUNCH_CHECKLIST.md) · [Chốt lát 1](operations/launches/slice-1.md) · [COST](operations/COST.md) |
| Design doc — lát 0 | [repo-restructure](design/repo-restructure.md) · [compose-and-gateway](design/compose-and-gateway.md) · [identity-and-auth](design/identity-and-auth.md) · [llm-gateway](design/llm-gateway.md) · [frontend-foundation](design/frontend-foundation.md) · [events-and-outbox](design/events-and-outbox.md) |
| Design doc — lát 1 | [data-foundation](design/data-foundation.md) · [catalog](design/catalog.md) · [search](design/search.md) · [checkout-saga](design/checkout-saga.md) · [payment-sim](design/payment-sim.md) · [review](design/review.md) · [tracking-and-experiment](design/tracking-and-experiment.md) · [recsys-v2](design/recsys-v2.md) · [storefront-ui](design/storefront-ui.md) |
| Design doc — lát 2 | [agent-v2](design/agent-v2.md) · [delegation-and-mandates](design/delegation-and-mandates.md) · [agent-eval](design/agent-eval.md) · [notification](design/notification.md) |
| Design doc — lát 3 | [ledger-and-payout](design/ledger-and-payout.md) · [returns](design/returns.md) · [seller-center](design/seller-center.md) · [catalog-enrichment](design/catalog-enrichment.md) · [demand-forecast](design/demand-forecast.md) · [promotion-uplift](design/promotion-uplift.md) |
| Design doc — lát 4 | [ops-console](design/ops-console.md) · [fraud-detection](design/fraud-detection.md) · [data-agent](design/data-agent.md) |
| Design doc — lát 5 | [k8s-migration](design/k8s-migration.md) · [payment-sandbox](design/payment-sandbox.md) · [external-agent-api](design/external-agent-api.md) |
| UI | [DESIGN_SYSTEM](ui/DESIGN_SYSTEM.md) |
| Mẫu | [ADR](templates/adr.md) · [Design doc](templates/design-doc.md) · [PR/FAQ](templates/prfaq.md) · [Postmortem](templates/postmortem.md) · [PRD](templates/prd.md) |
| Research | [../PROBLEM_FRAMING.md](../PROBLEM_FRAMING.md) · [../PRODUCT_RESEARCH.md](../PRODUCT_RESEARCH.md) · [../PRODUCT_RESEARCH_2.md](../PRODUCT_RESEARCH_2.md) · [../PRODUCT_RESEARCH_3.md](../PRODUCT_RESEARCH_3.md) (luồng nghiệp vụ của các công ty, bài báo gốc) · [../PRODUCT_RESEARCH_4.md](../PRODUCT_RESEARCH_4.md) (cold start, thuật toán nên thử) · [../REFACTOR_PLAN.md](../REFACTOR_PLAN.md) |
| Báo cáo | [Đợt 1](CROSS_CHECK_REPORT_batch1.md) · [Đợt 2 — lát 0](CROSS_CHECK_REPORT_batch2_slice0.md) · [Đợt 2 — lát 1](CROSS_CHECK_REPORT_batch2_slice1.md) · [Đợt 2 — lát 2](CROSS_CHECK_REPORT_batch2_slice2.md) · [Đợt 2 — lát 3–5](CROSS_CHECK_REPORT_batch2_slice3to5.md) · [PRD](CROSS_CHECK_REPORT_prd.md) · [Đổi nguồn dữ liệu](CROSS_CHECK_REPORT_data_sources.md) |
| Cho Claude Code | [../CLAUDE.md](../CLAUDE.md) |
