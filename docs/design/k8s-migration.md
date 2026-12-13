# Design doc: k8s-migration

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 5 · Service: toàn hệ thống (triển khai)
Liên quan: [PRD lát 5](../product/prd/slice-5.md), [ADR-0003](../architecture/adr/0003-compose-first-k8s-later.md), [compose-and-gateway](compose-and-gateway.md), [repo-restructure](repo-restructure.md), [SECRETS_AND_ACCESS](../security/SECRETS_AND_ACCESS.md), [COST](../operations/COST.md), [SLO](../operations/slo/SLO.md)

## 1. Bối cảnh và phạm vi
- ADR-0003: Compose tới hết lát 4, k3s trên EC2 ở lát 5; các service tuân thủ 12-factor từ đầu.
- Đã có (đọc code): `k8s/recsys-api` và `k8s/nlp-api` gồm Deployment (2 replica, readiness `/ready` và liveness `/health` tách riêng, `preStop` chờ 5 s, request/limit tài nguyên), Service, HPA. CI hiện build → quét Trivy → đẩy ECR → deploy EC2 qua SSM khi push `main`.
- Phạm vi: chạy **lớp ứng dụng** (service FastAPI, frontend, gateway, worker) trên k3s một node; lớp dữ liệu nặng (Kafka, Spark, Airflow, MinIO) giữ Compose hoặc dịch vụ quản lý.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** deploy bằng manifest có phiên bản; rolling update không gián đoạn; HPA cho recsys/search/agent; secret không nằm trong manifest; dựng/hạ bằng Terraform.
- **Không phải:** đa node HA, EKS (chi phí), service mesh.

## 3. Sản phẩm (lớp 1)
Không có thay đổi người dùng thấy. Giá trị: chứng minh vận hành được trên k8s (portfolio MLOps), deploy an toàn hơn.

## 4. Kỹ thuật (lớp 2)
### 4.1 Cụm
- k3s một node trên EC2. Tài liệu k3s nêu tối thiểu cho server 2 core / 2 GB, chưa tính tài nguyên workload ([k3s requirements](https://docs.k3s.io/installation/requirements) 📗); đo đạc của k3s cho một server có workload ở mức ~1,6 GB RAM ([resource profiling](https://docs.k3s.io/reference/resource-profiling) 📗). Cộng workload của dự án → ước tính instance ≥ 16 GB RAM cho lớp ứng dụng (*ước tính của tôi, đo lại bằng `kubectl top`*).
- Ingress: Traefik (k3s đóng gói sẵn — *kiểm theo phiên bản k3s khi cài*) → giữ được cách định tuyến theo host của compose-and-gateway, đổi label thành `IngressRoute`/`Ingress`.

### 4.2 Manifest
- Kustomize: `deploy/k8s/base/<service>/` + `overlays/{dev,ec2}`. Mẫu lấy từ `k8s/recsys-api` hiện có (probe tách, preStop, resource).
- Mỗi service: Deployment, Service, HPA (CPU hoặc metric tùy chỉnh), PodDisruptionBudget, ServiceAccount, NetworkPolicy (mặc định chặn, mở theo bảng gọi nội bộ).
- Migration DB: `Job` chạy Alembic trước Deployment (hook của công cụ deploy).
- Worker (outbox relay, consumer): Deployment riêng cùng image, lệnh khác.

### 4.3 Secret
External Secrets Operator đọc AWS Secrets Manager (SECRETS_AND_ACCESS) → `Secret` k8s. *Chưa research cài đặt trên k3s.* Không commit secret dạng base64.

### 4.4 CI/CD
Giữ build → Trivy → ECR. Thay bước "SSM chạy compose" bằng `kubectl apply -k overlays/ec2` (qua SSM hoặc runner trong VPC), tag image theo commit SHA (bỏ `:latest` như manifest hiện tại). Rollback: `kubectl rollout undo`.

### 4.5 Quan sát
Prometheus scrape theo annotation (đã có trong manifest), OTel collector DaemonSet → Jaeger; dashboard giữ nguyên tên metric.

## 5. ML/AI (lớp 3)
- Model artifact tải từ S3 bằng initContainer (thay vì nhét vào image — đúng nguyên tắc ADR-0003).
- vLLM GPU giữ ngoài cụm (Terraform phase2), gateway gọi qua địa chỉ nội bộ.

## 6. Vận hành (lớp 4)
- Runbook mới: node đầy RAM, pod CrashLoop, rollout kẹt.
- Chi phí: cụm chỉ bật khi demo (COST); script dựng/hạ < 15 phút.
- SLO giữ như SLO.md; kiểm bằng load test sau khi chuyển.

## 7. Bảo mật và quyền riêng tư
NetworkPolicy chặn mặc định; ServiceAccount riêng, không automount token khi không cần; Pod Security Standard mức `restricted` cho service ứng dụng; chỉ Ingress mở ra ngoài.

## 8. Phương án đã cân nhắc
- EKS: đúng production hơn nhưng phí control plane thường trực, trái chính sách "chỉ bật khi demo".
- Helm chart cho mỗi service: Kustomize đủ cho số overlay ít.

## 9. Câu hỏi mở
- Kafka trên k8s (Strimzi) hay giữ ngoài? Đề xuất: giữ ngoài ở lát 5.
- Cổng container của recsys: manifest dùng 8000, compose publish 8001 — kiểm và thống nhất khi viết base.

## 10. Nguồn
[k3s — Requirements](https://docs.k3s.io/installation/requirements) 📗 · [k3s — Resource profiling](https://docs.k3s.io/reference/resource-profiling) 📗 · Code: `k8s/recsys-api/*`, `.github/workflows/docker_build.yml`.
