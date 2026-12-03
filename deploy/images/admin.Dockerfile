# syntax=docker/dockerfile:1
# 관리자 페이지의 이미지(admin 21, ADR 0026 "이미지와 컨테이너", .scratch/admin/spec.md "이미지와 단독 compose").
# 바탕이 Node 라 파이썬 이미지의 Dockerfile 과 나눠 쓸 단계가 없어 따로 둔다. 빌드 컨텍스트는 저장소 루트이고 들일 파일은
# 같은 폴더의 admin.Dockerfile.dockerignore 가 고른다. 보통은 같은 폴더의 docker-bake.hcl 이 짓는다(`admin` 대상).
# 한 이미지만 손으로 지을 때:
#
#   docker build -f deploy/images/admin.Dockerfile \
#     --build-arg APP_VERSION=0.1.0-rc.1 --build-arg REVISION=<커밋 해시> \
#     --build-arg SOURCE=<저장소 주소> -t rag-engine-admin:0.1.0-rc.1 .
#
# 릴리스 번호(APP_VERSION)는 필수다. 주지 않으면 빌드가 실패한다(파이썬 이미지의 Dockerfile 과 같은 규칙이다). 번호는
# X.Y.Z 나 X.Y.Z-rc.N 꼴이다. 이 이미지에서 번호는 OCI 라벨에만 들어간다(관리자 페이지 앱은 자기 번호를 내지 않는다).
#
# 서버 주소는 http://server:8000 이고 지을 때 굳는다. Next 의 중계(rewrites)가 지을 때의 주소로 굳기 때문이다(admin 01 이
# 지을 때와 띄울 때 주소를 달리 주고 쟀다, .scratch/admin/probes/web_skeleton/run_out.txt 의 R). 단독 compose 의 서버 서비스
# 이름이 server 라 이 값이 맞는다. 다른 이름의 서버에 붙이려면 이 이미지를 --build-arg RAG_SERVER_URL=... 로 다시 짓는다.
# 반대로 RAG_MAX_UPLOAD_MB 는 뜰 때 읽는 값으로 둔다. 명세는 같은 이미지를 환경 변수만 달리해 띄워 한도가 뜰 때 읽히는 것을
# 쟀다고 적는다(.scratch/admin/probes/admin_port_relay 의 최소 앱과 환경 변수 RAG_PROBE_BODY_LIMIT 로 쟀고 이 이미지로
# 재지 않았다). 그 값을 읽는 코드는 파일 올리기 티켓(admin 15)이 Next 설정(web/apps/admin/next.config.ts)에 더했다. 이
# Dockerfile 은 그 값을 지을 때 넘기거나 구워 넣지 않고, 단독 compose 가 띄울 때 환경 변수로 준다.
#
# 바탕 이미지는 2026-12-02 에 받은 태그의 digest 다(docker buildx imagetools inspect <태그> --format
# '{{json .Manifest.Digest}}'). node:24-slim 이다. 올릴 때는 digest 를 새로 받아 바꾼다.
ARG NODE_IMAGE=node:24-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f

# ------------------------------ pnpm 을 켠 바탕(pnpm-ready) ------------------------------
# pnpm 의 버전은 web/package.json 의 packageManager 가 정한다. corepack 은 작업 폴더에서 가까운 package.json 을 읽으므로 이
# 바탕을 쓰는 단계는 작업 폴더가 web/ 아래다(CI 의 web 잡과 같다).
FROM ${NODE_IMAGE} AS pnpm-ready
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 \
    NEXT_TELEMETRY_DISABLED=1
RUN corepack enable pnpm

# ------------------------------ 짓기 ------------------------------
FROM pnpm-ready AS build
WORKDIR /build/web
# 의존성은 꾸러미 파일만 먼저 들여 깐다. 소스만 고친 변경에서 이 층이 다시 만들어지지 않는다.
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
COPY web/apps/admin/package.json apps/admin/
COPY web/packages/ui/package.json packages/ui/
COPY web/packages/api-client/package.json packages/api-client/
RUN pnpm install --frozen-lockfile
COPY web ./
# 원본 탭의 PDF 뷰어(pdf.js)를 받아 apps/admin/public/pdfjs 에 푼다. 버전과 sha256 은 스크립트가 고정하고, 다르면 여기서 빌드가
# 멈춘다. 개발 PC 에 이미 푼 것은 컨텍스트에 싣지 않으므로(admin.Dockerfile.dockerignore) 이 단계가 늘 새로 받는다. 푼 파일은
# 아래 runtime 이 이 단계에서 가져간다. 빠지면 원본 탭이 뷰어를 열지 못해, 지은 이미지에 파일이 든 것을 손으로 본다.
RUN node tools/fetch-pdfjs.ts
ARG RAG_SERVER_URL=http://server:8000
RUN RAG_SERVER_URL="${RAG_SERVER_URL}" pnpm --filter @rag-engine/admin build

# ------------------------------ 뜰 때 쓰는 의존성만 ------------------------------
# 개발 의존성(Storybook, Playwright, 시험 도구)은 이미지에 싣지 않는다. 앱과 두 패키지의 꾸러미 파일만 들이고 --prod 로
# 깐다. 작업 공간 패키지(@rag-engine/ui, @rag-engine/api-client)의 소스는 아래 runtime 이 따로 들인다.
FROM pnpm-ready AS prod-dependencies
WORKDIR /app/web
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
COPY web/apps/admin/package.json apps/admin/
COPY web/packages/ui/package.json packages/ui/
COPY web/packages/api-client/package.json packages/api-client/
RUN pnpm install --frozen-lockfile --prod --filter "@rag-engine/admin..."

# ------------------------------ 이미지 ------------------------------
FROM ${NODE_IMAGE} AS runtime
# tini 는 컨테이너의 1번 프로세스로 돌며 종료 신호를 앱에 넘기고 끝난 자식 프로세스를 거둔다(파이썬 이미지와 같은 까닭이다).
# 버전은 짓는 날 Debian 저장소에서 받으므로 digest 처럼 고정되지 않는다. 그 버전은 이미지의 소프트웨어 목록이 적는다.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tini \
 && rm -rf /var/lib/apt/lists/*
# 컨테이너는 root 가 아닌 사용자로 돈다(tech.md). 파이썬 이미지와 같은 uid·gid 10001 의 rag 사용자다. 쓰는 자리를 따로
# 만들지 않는다. 읽기 전용 파일 시스템에 /tmp 만 쓸 수 있게 띄워 로그인 화면(/login)이 200 인 것을 손으로 봤다(admin 21
# 티켓 Comments). 단독 compose 가 그렇게 띄운다(admin 22). 화면이 파일을 쓰는 기능을 더하면 그 티켓이 다시 본다.
RUN groupadd --gid 10001 rag \
 && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin rag
ARG APP_VERSION
ARG REVISION=unknown
ARG SOURCE=unknown
# 번호가 없거나 꼴이 틀리면 지금 실패시킨다. 저장소의 번호로 조용히 지어 라벨과 태그가 거짓이 되는 것보다 낫다.
RUN test -n "${APP_VERSION}" || { echo "APP_VERSION 빌드 인자가 필요하다(예: 0.1.0-rc.1)" >&2; exit 1; }; \
    printf '%s' "${APP_VERSION}" | grep -Ezq '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-rc\.[1-9][0-9]*)?$' \
      || { echo "APP_VERSION 은 X.Y.Z 나 X.Y.Z-rc.N 꼴이어야 한다: ${APP_VERSION}" >&2; exit 1; }
LABEL org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.source="${SOURCE}"
# NODE_OPTIONS 가 Next 보다 먼저 runtime/preload.cjs 를 불러온다(admin 22). 그 글이 둘을 한다. Node http 서버의 요청 한도(기본
# 300초)를 풀어 5분을 넘기는 느린 올리기가 끝까지 가게 하고, 중계 실패 줄(`Failed to proxy <주소>`)의 질의 문자열을 지운다.
# 풀면 느린 본문을 쥔 연결을 서버가 끊지 못하므로 관리 포트 앞의 프록시가 막는다(deploy/standalone/proxy/site.conf).
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    NODE_OPTIONS=--require=/app/web/apps/admin/runtime/preload.cjs
WORKDIR /app/web
# 소스(작업 공간 패키지 포함)를 먼저 들이고 그 위에 의존성과 지은 결과를 얹는다. 컨텍스트에는 node_modules 와 .next 가
# 없다(admin.Dockerfile.dockerignore).
COPY web ./
COPY --from=prod-dependencies /app/web/node_modules ./node_modules
COPY --from=prod-dependencies /app/web/apps/admin/node_modules ./apps/admin/node_modules
COPY --from=prod-dependencies /app/web/packages/ui/node_modules ./packages/ui/node_modules
COPY --from=prod-dependencies /app/web/packages/api-client/node_modules ./packages/api-client/node_modules
COPY --from=build /build/web/apps/admin/.next ./apps/admin/.next
COPY --from=build /build/web/apps/admin/public/pdfjs ./apps/admin/public/pdfjs
WORKDIR /app/web/apps/admin
USER 10001:10001
EXPOSE 3000
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["node_modules/.bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
