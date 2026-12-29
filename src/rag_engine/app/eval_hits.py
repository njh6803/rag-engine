"""질의 하나를 잰 결과에서 저장할 조각의 줄을 만든다(eval-screen 티켓 11, 명세 "데이터 모델과
마이그레이션").

어느 단계에서든 위쪽 10개에 든 조각이 줄 하나를 가진다. 줄은 조각의 글을 한 번만 들고 단계마다의
순위와 점수를 든다. 놓친 질의에는 기대 근거마다 그 기대 근거에 닿는 조각 하나를 더 남긴다. 가장 뒤의
단계에서 순위가 가장 위인 것이고, 어느 단계의 후보에도 없으면 그 문서에서 가장 앞의 것이다. 벡터
검색과 키워드 검색은 앞뒤가 없는 갈래라 함께 보아 순위가 위인 것을 고른다. 닿는 조각이 색인에
없으면 더하지 않는다.
"""

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from rag_engine.app.eval_metrics import TOP_K, document_of, reaches
from rag_engine.app.eval_run import Measurement
from rag_engine.app.eval_stages import Stage
from rag_engine.domain.entities import DiagnosedHit
from rag_engine.domain.eval_set import EvidenceItem, Expectation
from rag_engine.domain.evaluation_runs import RunHit, StagePlace

# 조각 하나를 가리키는 값. 진단용 검색의 줄과 색인의 조각이 같은 순번을 쓴다.
type _ChunkKey = tuple[UUID, int]

# 뒤의 단계부터다. 같은 줄의 단계는 앞뒤가 없어 함께 본다.
_TIERS: Final = ((Stage.RERANK,), (Stage.FUSED,), (Stage.KEYWORD, Stage.VECTOR))


def run_hits(item: EvidenceItem, measurement: Measurement) -> tuple[RunHit, ...]:
    """`item`의 질의를 잰 `measurement`에서 저장할 줄을 낸다."""
    found = _ranked_chunks(measurement)
    chosen = [
        key
        for key, chunk in found.items()
        if any(place.rank <= TOP_K for place in chunk.places.values())
    ]
    hits = {key: found[key].hit() for key in chosen}
    if measurement.outcome.miss is not None:
        for index, expectation in enumerate(item.evidence):
            best = _best_ranked(measurement, index)
            if best is not None:
                hits.setdefault(best, found[best].hit())
                continue
            first = _first_in_index(item, measurement, expectation)
            if first is not None:
                hits.setdefault(*first)
    return tuple(hits.values())


@dataclass(frozen=True, slots=True)
class _RankedChunk:
    """진단용 검색이 낸 조각 하나와 단계마다의 자리, 닿은 기대 근거."""

    hit_line: DiagnosedHit
    places: dict[str, StagePlace]
    matched: set[int]

    def hit(self) -> RunHit:
        line = self.hit_line.hit
        return RunHit(
            document_id=line.document_id,
            source=line.source,
            key=line.key,
            document_name=line.title,
            section=line.location.section,
            text=line.text,
            places=self.places,
            matched_evidence=tuple(sorted(self.matched)),
        )


def _key(line: DiagnosedHit) -> _ChunkKey:
    return (line.hit.document_id, line.ordinal)


def _ranked_chunks(measurement: Measurement) -> dict[_ChunkKey, _RankedChunk]:
    found: dict[_ChunkKey, _RankedChunk] = {}
    for stage, ranking in measurement.ranked.rankings.items():
        reach = measurement.outcome.reach[stage]
        for position, line in enumerate(ranking):
            chunk = found.setdefault(_key(line), _RankedChunk(line, {}, set()))
            chunk.places[stage.value] = StagePlace(
                position + 1, _score(measurement, stage, position)
            )
            chunk.matched.update(reach[position])
    return found


def _score(measurement: Measurement, stage: Stage, position: int) -> float:
    """`stage`의 순위에서 `position`(0부터)에 놓인 줄의 점수."""
    ranked = measurement.ranked
    if stage is Stage.RERANK and ranked.scores is not None:
        return ranked.scores[position]
    line = ranked.rankings[stage][position]
    score = {
        Stage.VECTOR: line.vector_score,
        Stage.KEYWORD: line.keyword_score,
        Stage.FUSED: line.hit.rrf_score,
    }.get(stage)
    if score is None:
        raise RuntimeError(f"{stage.value} 단계에 든 줄에 점수가 없다")
    return score


def _best_ranked(measurement: Measurement, evidence_index: int) -> _ChunkKey | None:
    """그 기대 근거에 닿는 조각 가운데 가장 뒤의 단계에서 순위가 가장 위인 것."""
    rankings = measurement.ranked.rankings
    for tier in _TIERS:
        reaching = [
            (position, stage, _key(rankings[stage][position]))
            for stage in tier
            if stage in rankings
            for position, reached in enumerate(measurement.outcome.reach[stage])
            if evidence_index in reached
        ]
        if reaching:
            return min(reaching)[2]
    return None


def _first_in_index(
    item: EvidenceItem, measurement: Measurement, expectation: Expectation
) -> tuple[_ChunkKey, RunHit] | None:
    """어느 단계의 후보에도 없을 때, 그 기대 근거의 문서에서 닿는 가장 앞의 조각."""
    ref = document_of(expectation)
    read = measurement.documents.get(ref)
    if read is None:
        return None
    for chunk in read.chunks:
        if reaches(expectation, ref, chunk.text, chunk.block_range, measurement.pages):
            matched = tuple(
                index
                for index, other in enumerate(item.evidence)
                if reaches(other, ref, chunk.text, chunk.block_range, measurement.pages)
            )
            source, key = ref
            return (read.document_id, chunk.ordinal), RunHit(
                document_id=read.document_id,
                source=source,
                key=key,
                document_name=read.title,
                section=chunk.section,
                text=chunk.text,
                places={},
                matched_evidence=matched,
            )
    return None
