# admin_port_relay 프로브의 브라우저 회차가 도는 이미지. Playwright 의 공식 이미지(브라우저가 들어 있다)에 같은 판의
# playwright 패키지를 npm 으로 더한다. 브라우저는 다시 받지 않는다.
FROM mcr.microsoft.com/playwright:v1.63.0-noble

ENV PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
WORKDIR /probe
RUN npm init -y > /dev/null && npm install --no-audit --no-fund playwright@1.63.0
