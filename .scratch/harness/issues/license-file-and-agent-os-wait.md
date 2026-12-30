# license-file-and-agent-os-wait: 저장소의 사용 조건을 LICENSE 파일로 알리고, agent-os가 qdrant-search 뒤의 출시 후보를 기다린다는 것을 계획에 적는다

**What to build:** agent-os 저장소의 0.1 설계(그 저장소의 ADR 0073, 2026-12-30)가 이 저장소에 넘긴 일 둘이다. 그 설계를 한 세션은 이 저장소에 쓸 수 없어 사용자가 지시문으로 옮겼다.

- **사용 조건.** 지금은 저장소에 라이선스 파일이 없어, 공개된 저장소를 본 사람이 써도 되는지 알 수 없다. 저장소 맨 위에 `LICENSE`를 두고 루트 `README.md`에 그 파일을 가리키는 한 줄을 더한다. 권리는 만든 사람(GitHub 계정 njh6803)에게 있고, 쓰려면 허락을 받아야 한다고 적는다. GitHub 약관에 따라 다른 이용자가 GitHub 안에서 보고 포크하는 것은 막지 않고, 저장소와 제품에 든 남의 것은 저마다의 라이선스를 따른다고도 적는다.
- **기다리는 곳.** agent-os의 제품 0.1(기한 2027-01-29)은 이 저장소의 기능 `qdrant-search`가 끝난 뒤에 나온 출시 후보를 담는다. 이 저장소의 계획에는 그 말이 없어, `qdrant-search`가 늦으면 다른 제품의 날짜가 밀린다는 것을 알 수 없다. 기능 계획과 전체 계획의 머리에 적는다.

**하지 않는 것.** 배포 파일 묶음과 이미지에 `LICENSE`를 넣는 일(지시문에 없다. 묶음 도구는 `deploy/standalone` 폴더만 담는다), 이미지에 든 오픈소스의 라이선스 글을 확인하는 일, 이 저장소의 0.1 날짜와 티켓의 차례를 바꾸는 일이다.

**대기열:** 없음

**Status:** done

- [x] 저장소 맨 위의 `LICENSE`에 위의 넷(권리자, 허락, 보고 포크하는 것, 남의 것)이 있다
- [x] 루트 `README.md`에 `LICENSE`를 가리키는 한 줄이 있다
- [x] `.scratch/qdrant-search/plan.md`에 누가 언제까지 어느 릴리스를 기다리는지와, 늦으면 어떻게 되는지가 있다
- [x] `.scratch/plan-head.md`에 같은 사실이 짧게 있고, `.scratch/plan.md`를 도구로 다시 만들었다

## Comments

- 2026-12-30 **글의 근거.** agent-os의 dev `b0c03fc`에서 ADR 0073의 "라이선스 파일", "날짜와 범위", "함께 담는 문서 검색 서버의 판"과 `.scratch/pilot-release/plan.md`를 읽었다. 머리글 "Copyright (c) 2026 njh6803. All rights reserved."는 그 기능 계획의 "라이선스 파일의 글"이 정한 것을 그대로 썼다. GitHub 약관은 원문(`github/docs` 저장소의 `github-terms-of-service.md`) D.5를 읽었다. 공개 저장소를 다른 이용자가 보고 포크하도록 허락한다고 적혀 있다.
- 2026-12-30 **남의 것의 예에 공공 문서를 더했다.** 지시문의 예는 오픈소스 라이브러리와 글꼴이다. 이 저장소에는 `evals/public-docs/documents/`에 다른 기관이 만든 문서도 커밋되어 있고, 문서마다의 이용 조건이 `evals/public-docs/documents.json`에 있다. 빼면 그 문서의 권리까지 만든 사람에게 있다는 글로 읽힌다.
