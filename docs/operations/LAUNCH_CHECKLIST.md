# Checklist phát hành mỗi lát cắt (Launch Checklist)

> Trạng thái: Draft · Ngày: 12/12/2026 · Phỏng theo Google SRE launch checklist và AWS Operational Readiness Review (DOCUMENTATION_PLAN). Sao chép thành `docs/operations/launches/slice-<n>.md` khi dùng.

## Sản phẩm
- [ ] PR/FAQ liên quan còn đúng; metric thành công đã có trong `TRACKING_PLAN.md`
- [ ] Event tracking mới đã phát và xuất hiện trong Iceberg

## Kiến trúc
- [ ] Design doc của lát cắt ở trạng thái Approved; ADR liên quan Accepted
- [ ] OpenAPI và schema event đã commit, kiểm tra tương thích pass

## Chất lượng
- [ ] Unit + integration + E2E pass; ca bắt buộc trong `TEST_STRATEGY.md` có test
- [ ] Load test đạt SLO
- [ ] Eval offline đạt ngưỡng (`EVAL_PLAN.md`)

## Bảo mật & dữ liệu
- [ ] Mục đe dọa liên quan trong threat model có biện pháp + test
- [ ] Không có bí mật trong repo (gitleaks pass)
- [ ] Dữ liệu cá nhân mới đã phân loại (`DATA_PRIVACY.md`)

## Vận hành
- [ ] `/health`, `/ready`, `/metrics` cho service mới
- [ ] Dashboard Grafana + cảnh báo SLO + runbook
- [ ] Trace đi xuyên suốt (một request demo có trace hoàn chỉnh trên Jaeger)
- [ ] Cách rollback đã thử
- [ ] Chi phí ước tính cập nhật trong `COST.md`

## Tài liệu
- [ ] `getting-started` chạy được từ máy sạch
- [ ] `scripts/check_docs.py` pass
