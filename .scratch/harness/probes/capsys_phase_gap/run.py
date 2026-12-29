"""`gap_out.txt`를 만든다. 로그 시험을 고치기 전과 뒤의 파일로 세 조건에서 다섯 번씩 따로 돌린다.

고치기 전의 파일은 `BEFORE_COMMIT`에서 꺼내 `tests/server/`에 잠깐 두고 끝나면 지운다. 저장소
루트에서 테스트 PostgreSQL을 띄우고 `RAG_TEST_*`를 준 뒤 친다. 사본의 이름은 pytest가 스스로
모으는 꼴(`test_*.py`)이 아니라서, 중간에 죽어 남아도 전체 시험에 섞이지 않는다. 남으면 지운다.

    uv run python .scratch/harness/probes/capsys_phase_gap/run.py
"""

import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
TEST = "tests/server/test_admin_evidence_check.py"
BEFORE_COPY = "tests/server/before_tmp_admin_evidence_check.py"
BEFORE_COMMIT = "c372c89"
# (LATE_LOG_MS, PHASE_GAP_MS)
CONDITIONS = (("0", "0"), ("50", "0"), ("50", "200"))
RUNS = 5
GUIDE = """
읽는 법: 줄마다 그 시험만 다섯 번 따로 돌린 pytest의 종료 코드(0 통과, 1 실패)와, 실패한 회차의
`AssertionError` 줄이다. before는 적힌 커밋의 시험 파일(줄을 넷까지 센다), after는 거절한 요청의
줄을 기다리는 시험 파일이다. late=50ms gap=0ms는 늦게 찍어도 실행 단계에 들어가면 읽힌다는
대조다.
"""


def run_once(file: str, late: str, gap: str) -> tuple[int, str]:
    env = os.environ | {"LATE_LOG_MS": late, "PHASE_GAP_MS": gap, "PYTHONPATH": str(HERE)}
    command = ["uv", "run", "pytest", "-p", "gap_plugin", file, "-k", "남지_않는다", "-q"]
    done = subprocess.run(
        [*command, "-p", "no:cacheprovider"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    failures = [
        line.removeprefix("E").strip()
        for line in done.stdout.splitlines()
        if line.startswith("E ") and "AssertionError" in line
    ]
    return done.returncode, failures[0] if failures else ""


def main() -> None:
    before = subprocess.run(
        ["git", "show", f"{BEFORE_COMMIT}:{TEST}"], cwd=ROOT, capture_output=True, check=True
    ).stdout
    copy = ROOT / BEFORE_COPY
    copy.write_bytes(before)
    lines: list[str] = []
    try:
        for late, gap in CONDITIONS:
            for label, file in ((f"before({BEFORE_COMMIT})", BEFORE_COPY), ("after", TEST)):
                results = [run_once(file, late, gap) for _ in range(RUNS)]
                codes = " ".join(str(code) for code, _ in results)
                messages = sorted({message for _, message in results if message}) or ["없음"]
                lines.append(f"{label} late={late}ms gap={gap}ms exit={codes}")
                lines.append(f"    실패 글귀: {' / '.join(messages)}")
    finally:
        copy.unlink()
    text = "\n".join(lines) + "\n" + GUIDE
    (HERE / "gap_out.txt").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
