# staged-scope-unknown-before-commit: 커밋이 전체 pytest를 도는지 미리 물어볼 명령이 없어, `deploy/` 아래의 `.md`와 일지만 고친 커밋을 문서 커밋이라고 알리고 받은 차례에 전체 pytest가 돌았다

**상태:** 열림
**어디로:** `tools/run_checks.py`(검사를 띄우지 않고, 지금 스테이징한 파일로 pytest를 문서 시험으로 좁히는지 전체를 도는지와 좁히지 못하게 한 파일을 찍는 인자. 검사의 판정은 바꾸지 않는다)
**승인:** 자체 승인 2026-12-29, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-28-2317-api-port-and-bind-in-env.md, ADR 불필요 2회차 2027-01-01, 일지 2027-01-01-0222-05-license-text-and-image-compare-command.md(문서 커밋으로 보고 시간 제한 10분으로 친 커밋이 전체 pytest를 돌았다).

`is_doc_path`는 `docs/`와 `.scratch/` 아래의 `.md`처럼 정해진 자리만 문서로 친다. 설치 안내(`deploy/standalone/README.md`)는 `.md`지만 문서가 아니라, 안내만 고친 커밋도 전체 pytest를 돈다. 개발 PC는 무거운 실행을 한 번에 하나만 돌려, 잘못 알린 차례가 다른 세션의 대기에도 닿는다. 11분쯤 돈 뒤에 알아채고 멈췄다.
