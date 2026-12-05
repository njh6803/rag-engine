# documents-page-count-test-races-list-fetch: 문서 화면 시험 하나가 제목만 기다린 뒤 목록 응답이 와야 그려지는 수를 바로 찾아, CI에서 한 번 빨갰다

**상태:** 열림
**어디로:** `web/apps/admin/components/pages/DocumentsPage.test.tsx`(113~123행의 시험이 제목을 기다린 뒤 `getAllByText("1,284")`로 수를 바로 찾는다. 수는 목록 응답이 온 뒤에 그려지므로 `findAllByText`처럼 기다리는 꼴로 바꾼다. 고치기 전에 목록 응답을 늦춰 빨강을 먼저 본다)
**승인:** 자체 승인 2026-12-05, 1회차(고침이라 추가 기준 횟수를 보지 않고 반영한다. CI 한 번이 빨갰을 뿐 잃은 작업이 없어 손상이 아니다), 일지 2026-12-05-0515-backup-upgrade-design.md, ADR 불필요

PR 158의 둘째 푸시(머리 `f62d406`)에서 CI의 `web` 잡이 이 시험 하나로 빨갰고(1411개 가운데 1개), 그것을 모으는 `verify`도 빨갰다. 오류는 `Unable to find an element with the text: 1,284`였고 120행에서 났다. 그 PR은 문서만 바꿨고, 같은 화면 코드가 앞 머리 `b1aefcb`의 `web` 잡에서는 통과했다.

원인은 코드를 읽어 짚은 것이고 재현하지는 않았다. `web/apps/admin/components/pages/DocumentsPage.tsx` 115~116행은 제목을 목록이 오기 전에도 그리고, 옆의 수는 목록이 온 뒤에만 그린다(`count={list === undefined ? undefined : COUNT.format(list.total)}`). 시험은 제목을 `findByRole`로 기다린 뒤 수를 기다리지 않고 찾는다. 제목이 그려지고 목록 응답이 아직 오지 않은 틈에 걸리면 수가 화면에 없다.

만료한 `load-sensitive-time-tests`(시간 단언 시험의 종류)와는 다른 꼴로 봤다. 시간 한도에 걸린 것이 아니라 기다리지 않는 찾기다. 같은 꼴(다른 것을 기다린 뒤, 응답이 와야 그려지는 것을 바로 찾는다)이 이 파일과 다른 화면 시험에 더 있는지는 보지 않았다.
