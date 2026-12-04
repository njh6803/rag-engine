# admin-image-context: 관리자 페이지 이미지의 짓기 문맥에 브라우저 시험 산출물이 실리지 않게 한다

**What to build:** 릴리스 실행 47273025284(https://github.com/njh6803/rag-engine/actions/runs/47273025284, 병합 커밋 `c0c1fc9`)의 `build` 잡이 "시험한 이미지와 올린 이미지 대조"에서 멈췄다. `admin`의 시험한 이미지 설정 `sha256:77c452…`과 올린 이미지 설정 `sha256:491a8f…`가 달랐고 `server`와 `worker`는 같았다. 번호 태그(`v0.1.0-rc.3`)와 GitHub 릴리스는 나가지 않았고 레지스트리에는 커밋 태그 이미지만 올라갔다. 원인은 `deploy/images/admin.Dockerfile.dockerignore`가 Playwright의 기본 산출물 폴더 이름(`**/test-results`와 `**/playwright-report`)만 정확히 빼서 설치본 브라우저 시험(admin 23)이 다른 이름으로 정한 산출물 폴더 `test-results-installed`와 `playwright-report-installed`가 짓기 문맥에 실리는 것이다. 릴리스는 시험용으로 한 번 짓고, 단독 compose 시험(그 시험이 브라우저 시험을 띄우며 `web/apps/admin/test-results-installed/`를 만든다)을 돌린 뒤, 올릴 이미지를 다시 짓는다. 두 번째 짓기의 `COPY web ./` 층에 그 폴더가 들어 설정이 갈린다. `web/`을 통째로 복사하는 이미지가 `admin`뿐이라 `admin`만 갈렸다. 같은 이미지 문맥을 쓰는 파이썬 이미지의 `Dockerfile.dockerignore`는 `web/`을 열지 않아 영향이 없다.

고침은 `.dockerignore`의 두 줄을 폴더 이름의 앞부분으로 거르는 글롭(`**/test-results*`, `**/playwright-report*`)으로 바꾸는 것이다. 짓기 문맥을 직접 재현했다(`docker build`로 `web`을 복사하는 임시 Dockerfile에 같은 `.dockerignore`를 붙여, 고치기 전에는 `/w/apps/admin/test-results-installed`가 실리고 고친 뒤에는 시험 산출물 폴더가 하나도 실리지 않는 것을 봤다. 임시 파일은 지웠다). 실제 `admin` 이미지를 두 번 지어 설정 해시가 같아지는 것까지는 재지 않았다. 그것은 이 핫픽스를 main에 병합한 뒤의 릴리스 실행이 본다.

**대기열:** 없음

**Status:** done

- [x] `admin.Dockerfile.dockerignore`가 `**/test-results*`와 `**/playwright-report*`로 시험 산출물 폴더를 모두 뺀다(설치본 시험의 두 폴더가 짓기 문맥에 실리지 않는다)
- [x] 그 `.dockerignore`가 `web/apps/admin/playwright*.config.ts`(와 그 아래 폴더의 설정)가 정한 산출물 폴더 이름을 모두 거르는지 지키는 시험이 있고, 고치기 전의 파일에서 빨갛다
- [x] 검사 넷이 초록이다

## Comments

**재현.** 저장소 루트에서 `deploy/images/tmpcheck.Dockerfile`(`FROM busybox`, `COPY web /w`, `RUN find /w -name "test-results*" -o -name "playwright-report*" | sort`)과 그 옆에 `admin.Dockerfile.dockerignore`를 복사한 `tmpcheck.Dockerfile.dockerignore`를 만들고 `docker build --no-cache --progress=plain -f deploy/images/tmpcheck.Dockerfile .`를 돌렸다. 고치기 전에는 출력에 `/w/apps/admin/test-results-installed`가 있었고, 고친 뒤에는 시험 산출물 폴더가 하나도 나오지 않았다(손으로 봤다. 임시 파일 둘은 지웠고 커밋하지 않았다). 새 시험은 옛 파일(`git show origin/main:deploy/images/admin.Dockerfile.dockerignore`)로 되돌렸을 때 빨갛게(종료 1) 되고 고친 파일에서 초록(종료 0)이다.

**남은 일(이 티켓의 체크박스가 아니다).** 실제 `admin` 이미지를 두 번 지어 설정 해시가 같아지는 것은 재지 않았다. 이 핫픽스를 main에 병합한 뒤의 릴리스 실행이 끝까지 초록이고 번호 태그(`v0.1.0-rc.3`)와 GitHub 릴리스가 나가는 것을 `next-session` `merge.md`의 "릴리스를 기다린다"가 본다. 초록이 아니면 이 원인 하나만으로 닫히지 않은 것이다(같은 빌더의 BuildKit 캐시가 밀려 `.next`의 빌드 ID가 달라지는 길이 있다).
