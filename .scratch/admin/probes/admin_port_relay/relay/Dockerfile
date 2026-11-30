# admin_port_relay 프로브가 관리자 페이지 자리에 세우는 최소 Next 앱의 이미지. 제품의 이미지가 아니다.
# 의존성은 npm 이 공개 레지스트리에서 받는다(next, react, react-dom 과 그 전이 의존). 받은 판은 run.py 가 찍는다.
FROM node:24-trixie-slim

ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY next.config.mjs ./
COPY app ./app
ARG RAG_PROBE_UPSTREAM=http://server:8000
RUN RAG_PROBE_UPSTREAM=${RAG_PROBE_UPSTREAM} node node_modules/next/dist/bin/next build

ENV NODE_ENV=production
USER node
EXPOSE 3000
CMD ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
