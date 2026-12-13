# ADR-0010: Frontend monorepo — pnpm workspace + Turborepo

Trạng thái: **Proposed** · Ngày: 12/12/2026
Liên quan: ADR-0001; ARCHITECTURE_V2 mục 14

## Bối cảnh
3 app Next.js (`storefront`, `seller`, `ops`) dùng chung design system, API client, tracking SDK, auth.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| **pnpm workspace + Turborepo** | Nhẹ, cache build/test theo package, phổ biến với Next.js | Ít tính năng sinh code hơn Nx |
| Nx | Nhiều tính năng, đồ thị phụ thuộc | Nặng, nhiều cấu hình |
| 3 repo riêng | Đơn giản từng repo | Chia sẻ code khó, lệch phiên bản |

## Quyết định (đề xuất)
`frontend/` là pnpm workspace: `apps/{storefront,seller,ops}`, `packages/{ui,api-client,tracking,auth,config}`; Turborepo chạy build/lint/test theo thay đổi.

## Hệ quả
- CI frontend dùng cache Turborepo; chỉ build app bị ảnh hưởng.
- Đây là đề xuất dựa trên hiểu biết chung, **chưa research so sánh**; xác nhận trong design doc `frontend-foundation`.
