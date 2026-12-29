#!/bin/bash
# 재색인이 실패하는 장면을 지금 코드(now 사본)와 새 규칙을 더한 코드(carry 사본)에서 돌린다.
#   쓰는 법(저장소 루트에서): run.sh <support/make_copies.sh가 만든 폴더> <출력을 둘 폴더>
# RAG_TEST_DATABASE_URL이 필요하다. 값과 띄우는 법은 compose.test.yml 머리 주석에 있다.
# 셋을 모두 돌린 뒤, 하나라도 실패했으면 1로 끝낸다.
set -eu
COPIES=$1
OUT=$2
FAILED=0
trial() { # <출력 이름> <사본> <시험 파일>
  local copy=$COPIES/$2
  PYTHONPATH=$copy/src:$copy uv run --no-sync python -m pytest -c "$copy/pyproject.toml" --rootdir "$copy" \
    "$copy/tests/app/$3" -s -q -p no:cacheprovider >"$OUT/$1" 2>&1 ||
    { echo "$1: pytest 종료 코드 $?" >&2; FAILED=1; }
}
trial before.txt now test_carry_trial.py
trial after.txt carry test_carry_trial.py
trial recover.txt carry test_carry_recover.py
exit "$FAILED"
