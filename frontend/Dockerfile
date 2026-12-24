# Một Dockerfile cho cả 3 app: docker build --build-arg APP=storefront frontend/
# Next.js `output: standalone` → image chạy chỉ cần node + .next/standalone.
FROM node:22-alpine AS build
ARG APP
RUN test -n "$APP" && corepack enable
WORKDIR /repo
ENV NEXT_TELEMETRY_DISABLED=1
# Lockfile + package.json trước để cache lớp cài đặt
COPY pnpm-lock.yaml pnpm-workspace.yaml package.json ./
COPY apps/storefront/package.json apps/storefront/
COPY apps/seller/package.json apps/seller/
COPY apps/ops/package.json apps/ops/
COPY e2e/package.json e2e/
COPY packages/auth/package.json packages/auth/
COPY packages/ui/package.json packages/ui/
COPY packages/api-client/package.json packages/api-client/
COPY packages/config/package.json packages/config/
COPY packages/telemetry/package.json packages/telemetry/
COPY packages/tracking/package.json packages/tracking/
RUN pnpm install --frozen-lockfile --filter "${APP}..."
COPY . .
RUN pnpm --filter "${APP}" build

FROM node:22-alpine
ARG APP
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0 APP=${APP}
WORKDIR /app
COPY --from=build --chown=node:node /repo/apps/${APP}/.next/standalone ./
COPY --from=build --chown=node:node /repo/apps/${APP}/.next/static ./apps/${APP}/.next/static
COPY --from=build --chown=node:node /repo/apps/${APP}/public ./apps/${APP}/public
USER node
EXPOSE 3000
CMD ["sh", "-c", "exec node apps/${APP}/server.js"]
