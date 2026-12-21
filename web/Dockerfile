# syntax=docker/dockerfile:1
FROM node:26-alpine AS base
# Node 25 부터 이미지에 corepack 이 없다. package.json 의 packageManager(pnpm 판)를 따르려면 직접 설치한다.
RUN npm install -g corepack@0.37.0 && corepack enable

FROM base AS deps
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

FROM base AS build
WORKDIR /app
# 빌드 때 넣는 값이 없다: 화면은 같은 도메인의 /api, /memory만 부르므로 이미지 하나로 어디서나 돈다.
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN pnpm build

FROM node:26-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
# standalone 출력에는 public 폴더가 들어 있지 않다. 로고 같은 정적 파일을 따로 넣는다.
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
