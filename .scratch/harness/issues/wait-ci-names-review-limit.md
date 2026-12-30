# wait-ci-names-review-limit: CodeRabbit이 한도에 걸려 리뷰하지 못하면, CI 대기 도구가 "요청되지 않았다"고 하지 않고 어느 한도인지와 다음에 할 일을 알린다

**What to build:** CI와 리뷰 봇이 끝나기를 기다리는 `tools/wait_ci.py`는, PR에 `@coderabbitai review`를 남겨도 CodeRabbit이 한도에 걸려 리뷰하지 않으면 `끝: CodeRabbit 리뷰가 요청되지 않았다. @coderabbitai review 를 남기고 다시 띄운다`로 끝난다. 그 말대로 다시 요청하면 또 거절되고, 시간당 한 번뿐인 리뷰 몫을 헛되이 쓸 수 있다. 거절됐을 때도 검사 줄(체크 런)은 요청하기 전과 똑같은 `Review skipped`로 남을 수 있고, 그때 까닭은 PR에 달린 CodeRabbit의 글에만 있다.

그래서 도구는 "요청되지 않았다"고 끝내기 직전에 PR 코멘트를 읽는다. 이 머리 커밋 뒤에 저장소 관계자가 남긴 요청이 있고, 그 요청 뒤에 CodeRabbit이 거절했다고 적었으면 아래처럼 끝난다.

| PR에 있는 것 | 끝 줄이 알리는 것 | 종료 코드 |
|---|---|---|
| 답 코멘트 `Review rate limited`나, 이 머리를 본 요약 코멘트의 `Review limit reached` | 시간당 한도라 리뷰가 없다는 것, 풀리는 시각(글에 분이 적혀 있을 때), 그 전에는 다시 요청하지 않는다는 것 | 0 |
| 답 코멘트 `Review skipped: N files exceed the limit of M` | 파일 수 한도라 리뷰가 없다는 것, 다시 요청하지 않고 검사와 다른 리뷰로 판정한다는 것 | 0 |
| 요청은 있는데 거절의 글이 없다 | 요청했는데 거절의 글이 없다는 것, PR의 CodeRabbit 코멘트를 보라는 것 | 4 |
| 이 머리 뒤의 요청이 없다 | 지금과 같다(요청하라고 한다) | 4 |

**옛 거절의 글을 새 요청의 답으로 읽지 않게 하는 것 둘.** 리뷰 없이 통과(0)로 끝나면 병합으로 이어지기 때문이다. 요약 코멘트의 한도 구획은 `between <base> and <head>`의 뒤 커밋이 지금 머리일 때만 읽는다. 그리고 요청을 처음 본 때부터 90초를 기다린다. 요청이 받아들여졌다면 그 안에 검사 줄이 진행 중으로 바뀐다.

**PR 직전 리뷰가 더한 것.** GitHub의 기본 검사 목록은 앞 실행을 접으므로, 접지 않은 CodeRabbit 실행(`filter=all`)에 끝나지 않은 것이 있으면 기다린다. 공개 저장소라 저장소 관계자(`OWNER`, `MEMBER`, `COLLABORATOR`)의 요청만 센다. 코멘트를 읽지 못하면 다시 요청하라고 끝내지 않고 코멘트를 보고 정하라고 끝낸다.

거절을 종료 0으로 두는 것은, 체크 런이 `Review rate limited`로 끝난 경우를 도구가 이미 "통과, 리뷰는 없음"으로 끝내는 것과 같게 하기 위해서다. 다른 검사가 실패했으면 지금처럼 실패(1)가 먼저다.

**거절의 글을 어디서 읽는지.** 2026-12-30에 이 저장소의 CodeRabbit 코멘트 684개를 `gh api "repos/{owner}/{repo}/issues/comments?per_page=100&page=<N>"`으로 받아 손으로 봤다(커밋한 프로브는 없다).

- 답 코멘트는 `Action not completed` 아래에 `Review rate limited.`(146개), `Review rate limited. More included reviews will be available in N minutes.`(22개), `Review skipped: N files exceed the limit of N.`(3개 가운데 2개, 나머지 하나는 머리말 없이 그 문장만)을 적는다.
- 요약 코멘트는 `rate limited by coderabbit.ai` 표지 사이에 `Review limit reached`와 `Next included review available in N minutes.`를 적는다. 그 구획 168개 모두에 `between <base> and <head>.` 줄이 있었다.
- 2026-12-28 이후에 남긴 요청에는 2분 안에 달린 답 코멘트가 없었다. 그래서 지금은 요약 코멘트가 주로 읽히는 자리다.
- 열린 PR 345가 2026-12-30 12:58(UTC)에 이 상태였다. 체크 런은 `Review skipped`이고, 요청(12:58:12) 뒤 12:58:33에 고쳐진 요약 코멘트가 `Next included review available in 22 minutes.`를 적었다.

**대기열:** wait-ci-coderabbit-file-limit

**Status:** done

- [x] 고치기 전에 실패하는 시험이 있다: 요청 뒤에 시간당 한도나 파일 수 한도의 글이 있는 PR에서 지금 도구가 `리뷰가 요청되지 않았다`로 끝나 빨갛다
- [x] 위 표의 네 갈래를 `tests/tools/test_wait_ci.py`가 고정한다
- [x] 앞 머리의 요청, 요청보다 앞선 거절의 글, 앞 머리를 본 한도 구획, 사람이 쓴 글, 답 코멘트 본문에 인용된 `Review rate limited`를 거절로 읽지 않는 시험이 있다
- [x] 대기 중에 들어온 요청을 처음 본 때부터 90초를 기다리는 시험이 있다
- [x] 접힌 진행 중 실행이 있으면 기다리고, 관계자가 아닌 사람의 요청을 세지 않는 시험이 있다
- [x] 코멘트를 읽지 못하면 통과로 끝내지 않고, 읽지 못했다는 줄과 코멘트를 보고 정하라는 끝 줄로 끝난다
- [x] `tools/wait_ci.py` 독스트링의 판정과 못 보는 것이 고친 동작과 맞고, 새로 적은 못 보는 것마다 시험이 있다
- [x] 실제 PR의 코멘트로 판정을 한 번 돌려 본다
- [x] 손으로 치는 검사 다섯(테스트, 린트, 포맷 검사, 타입체크, import 경계)이 초록이다(테스트는 커밋의 pre-commit이 갈음한다)
