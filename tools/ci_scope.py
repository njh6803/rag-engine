"""문서만 바꾼 PR 인지 갈라, CI 가 오래 걸리는 시험을 좁힐지 정한다(하네스 티켓
skip-repeated-full-tests).

CI 의 `scope` 잡이 체크아웃 다음에 부르고, `python` 잡과 `visual` 잡이 그 답을 기다린다. 문서만 바꾼
PR 에서 `python` 잡은 전체 pytest 대신 문서를 읽는 시험(`CI_DOC_TESTS`)만 돌고, `visual` 잡은 화면
사진 비교와 스토리 시험을 건너뛴 채 성공으로 끝난다. 잡 자체를 건너뛰면 필수 검사 `verify` 가
빨강으로 세기 때문이다. 이 스크립트를 부르는 시점에는 uv 를 아직 준비하지 않았으므로 표준
라이브러리만 쓰고 `python3 tools/ci_scope.py` 로 부른다(가져다 쓰는 두 도구도 표준 라이브러리만
쓴다).

판정(`decide`)은 이벤트 이름, PR 의 base 브랜치, 바뀐 경로만 받는 순수 함수다. 좁히는 것은 base 가
dev 인 PR 이 문서만 바꿨다고 확실히 읽힐 때뿐이고, 나머지는 모두 전체를 돈다.

- 문서의 범위는 커밋 때와 같다(`tools/run_checks.py` 의 `docs_only`). 범위를 두 벌 두지 않는다.
- base 가 main 인 PR(출시 PR, 핫픽스)은 문서만 바꿨어도 전체를 돈다. 운영에 내보내는 자리다.
- 푸시와 수동 실행은 전체를 돈다. 좁힌 PR 이 놓친 시험은 병합 뒤의 dev 푸시에서 빨개진다.
- 바뀐 경로를 읽지 못했거나(None) 비었으면 전체를 돈다.

바뀐 경로는 `tools/eval_gate_paths.py` 의 `changed_paths` 로 읽는다. merge-base 와 PR 머리의 두
나무를 견준 것이고, 이름을 바꾼 파일은 옛 경로와 새 경로를 모두 센다. 마지막 커밋이 문서만이어도 앞
커밋이 바꾼 코드가 머리에 남아 있으면 전체를 돈다.

`CI_DOC_TESTS` 는 커밋 때의 문서 시험(`DOC_STATE_TESTS`)에 넷을 더한 것이다. 마크다운 표와 줄 구분
문자와 인용은 커밋 때 pre-commit 의 다른 훅이 보아 그 목록에 없지만, CI 에서는 pytest 만 본다. 지침
검사, 커밋 검사, 노트 검사는 CI 에서도 따로 도는 스텝이 있어 더하지 않는다.

CLI 는 둘이다. 인자 없이 부르면 환경 변수 `GITHUB_EVENT_NAME`, `PR_BASE_REF`, `PR_BASE_SHA`,
`PR_HEAD_SHA` 를 읽어 `docs_only=true` 나 `docs_only=false` 를 `GITHUB_OUTPUT` 파일에 쓰고 표준
출력에 이유와 함께 찍는다. `--doc-tests` 는 좁힌 PR 이 돌 시험을 한 줄에 하나씩 낸다. 워크플로는 그
줄들을 `xargs uv run pytest -q` 에 넘긴다. 줄이 하나도 없으면 pytest 가 인자 없이 떠 전체를 돈다.

못 보는 것. (1) 문서를 읽는데 `CI_DOC_TESTS` 에 없는 시험은 문서만의 PR 에서 돌지 않는다. 그런
시험이 있으면 병합 뒤의 dev 푸시에서야 빨개진다. 목록을 어떻게 찾았고 그 감사가 무엇을 보지
못했는지는 `tools/run_checks.py` 독스트링의 "좁힌 길이 못 보는 것"이 적는다. (2) 열린 PR 의 base 를
dev 에서 main 으로 바꿔도 CI 가 다시 돌지 않아(`ci.yml` 의 on 에 edited 가 없다), 좁힌 초록이 main
으로 가는 PR 에 남는다. base 를 바꿨으면 커밋을 하나 더 푸시해 전체를 돌린다. (3) 확장자만 `.md` 인
코드는 문서로 읽는다.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

if __package__ in (None, ""):  # 스크립트로 부르면 저장소 루트가 import 경로에 없다
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.eval_gate_paths import PULL_REQUEST, changed_paths  # noqa: E402
from tools.run_checks import DOC_STATE_TESTS, docs_only  # noqa: E402

# 좁히는 PR 의 base 브랜치.
NARROWED_BASE = "dev"
CI_DOC_TESTS: tuple[str, ...] = (
    *DOC_STATE_TESTS,
    "tests/tools/test_check_md_tables.py::test_이_저장소의_표는_전부_GFM_에서_깨지지_않는다",
    "tests/tools/test_check_line_separators.py"
    "::test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다",
    "tests/tools/test_check_quotes.py::test_CLI_진입점이_알려진_빨강을_출력한다",
    "tests/tools/test_check_quotes.py::test_CLI_는_경고가_없어도_본_인용_수를_출력한다",
)
USAGE = "쓰는 법: ci_scope.py [--doc-tests]"


def decide(event_name: str, base_ref: str, changed: Sequence[str] | None) -> tuple[bool, str]:
    """문서만 바꾼 PR 로 보고 좁힐지와 그 이유. 순수 함수다."""
    if event_name != PULL_REQUEST:
        return False, f"PR 이 아닌 실행({event_name or '빈 값'})은 전체를 돈다"
    if base_ref != NARROWED_BASE:
        return False, f"base 가 {NARROWED_BASE} 가 아닌 PR({base_ref or '빈 값'})은 전체를 돈다"
    if not changed:
        return False, "바뀐 경로를 읽지 못했거나 비어 있어 전체를 돈다"
    if not docs_only(changed):
        return False, "문서가 아닌 파일이 바뀌어 전체를 돈다"
    return True, f"문서만 바뀌었다(바뀐 파일 {len(changed)}개)"


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    repo: Path | None = None,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--doc-tests"]:
        print("\n".join(CI_DOC_TESTS))
        return 0
    if args:
        print(USAGE, file=sys.stderr)
        return 2
    environ = os.environ if env is None else env
    root = Path.cwd() if repo is None else repo
    event = environ.get("GITHUB_EVENT_NAME", "")
    changed: list[str] | None = None
    if event == PULL_REQUEST:
        changed = changed_paths(
            root, environ.get("PR_BASE_SHA", ""), environ.get("PR_HEAD_SHA", "")
        )
    narrowed, reason = decide(event, environ.get("PR_BASE_REF", ""), changed)
    line = f"docs_only={'true' if narrowed else 'false'}"
    print(f"{line} ({reason})")
    output = environ.get("GITHUB_OUTPUT", "")
    if output:
        with open(output, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
