# cloud-standalone-images-need-proxy-ca: 클라우드 컨테이너에서 단독 compose 시험의 이미지를 지으려면 저장소에 적히지 않은 준비가 여럿 든다

**상태:** 열림
**어디로:** `.claude/rules/tests.md`(또는 단독 compose 시험의 모듈 설명)
**승인:** 자체 승인 2026-12-29. 1회차. 일지 `2026-12-29-1759-real-install-scene-and-feature-note.md`. ADR 불필요. 더하는 것이라 다섯 번째에 반영한다. 2회차 2026-12-31, 일지 2026-12-31-1402-18-switch-search-to-qdrant.md(평가 compose의 임베딩 컨테이너가 프록시의 CA를 몰라 모델을 받지 못해, 저장소 밖의 덧붙임 파일로 CA를 넣었다). 2027-01-01-0302-04-restart-reindex-without-timeout.md(3회차, 2027-01-01). 4회차 2027-01-01, 일지 2027-01-01-0222-05-license-text-and-image-compare-command.md(적힌 준비를 모르고 지어 apt에서 한 번 실패했다). 5회차 2027-01-01, 일지 2027-01-01-1727-24-scenes-remeasure-and-feature-note.md(적힌 준비를 모르고 지어 bake 가 자체 서명 인증서 오류로 한 번 실패했다. 다섯 번째라 chore 배치 조건이다).

든 준비는 이렇다. 베이스 이미지에 프록시의 CA를 더한 로컬 사본을 만들어 bake의 `PYTHON_IMAGE`, `NODE_IMAGE`로 넘긴다. apt가 HTTPS와 프록시를 거치게 한다. 빌드에 `--allow network.host`와 `network=host`를 준다. 환경의 허용 호스트에 `deb.debian.org`를 더한다. 모델은 `HF_HUB_DISABLE_XET=1`로 컨테이너 밖에서 받아 `RAG_STANDALONE_MODELS`로 넘긴다.
