#!/bin/bash
# 저장소의 사본 넷을 만든다. 제품 코드를 고치지 않고 바꾼 코드를 재려는 것이다.
#   쓰는 법(저장소 루트에서): make_copies.sh <사본을 둘 빈 폴더> [커밋, 기본 025004b]
#   now     고치지 않은 코드.
#   qdrant  후보를 뽑는 일을 Qdrant가 한다(support/qdrant_search.py).
#   tsrank  PostgreSQL만 쓰되 키워드 순위의 점수 함수만 ts_rank로 바꾼다.
#   carry   재색인의 새 규칙 둘을 더한다(reindex-failure/patch_carry.py).
# 돌릴 때는 PYTHONPATH=<폴더>/<사본>/src 를 앞에 붙여 사본의 코드가 먼저 잡히게 한다.
set -eu
HERE=.scratch/qdrant-search/probes
OUT=$1
COMMIT=${2:-025004b}
for name in now qdrant tsrank carry; do
  mkdir -p "$OUT/$name"
  git archive "$COMMIT" src tests tools pyproject.toml | tar -x -C "$OUT/$name"
done

ADAPTERS=src/rag_engine/adapters
cp $HERE/support/qdrant_search.py "$OUT/qdrant/$ADAPTERS/qdrant_search.py"
sed -i \
  -e 's/^from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex$/from rag_engine.adapters.qdrant_search import QdrantSearchIndex/' \
  -e 's/PostgresVectorIndex(connection)/QdrantSearchIndex(connection)/' \
  "$OUT/qdrant/$ADAPTERS/postgres/unit_of_work.py"
grep -q 'self.index = QdrantSearchIndex(connection)' "$OUT/qdrant/$ADAPTERS/postgres/unit_of_work.py"

sed -i 's/ts_rank_cd(c.keywords, q.query)/ts_rank(c.keywords, q.query)/g' \
  "$OUT/tsrank/$ADAPTERS/postgres/vector_index.py"
grep -q 'ts_rank(c.keywords, q.query)' "$OUT/tsrank/$ADAPTERS/postgres/vector_index.py"

uv run --no-sync python $HERE/reindex-failure/patch_carry.py "$OUT/carry"
for name in now carry; do
  cp $HERE/reindex-failure/trial_reindex.py "$OUT/$name/tests/app/test_carry_trial.py"
done
cp $HERE/reindex-failure/trial_recover.py "$OUT/carry/tests/app/test_carry_recover.py"
echo "사본 넷을 $OUT 에 만들었다"
