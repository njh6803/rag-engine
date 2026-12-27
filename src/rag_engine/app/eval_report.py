"""평가 보고서의 값과 Markdown(티켓 search-eval 04, 명세 "보고서").

`report.json`이 원천이고 `report.md`는 같은 값을 사람이 읽는 표로 옮긴 것이다. 보고서에는 질의의
글과 조각의 글을 싣지 않고 식별자(질의 목록 이름, 기대 근거의 `id`)로만 가리킨다. 이 유스케이스를
관리자 페이지가 설치처의 평가에 다시 쓸 때 질문과 문서 내용이 보고서 파일로 번지지 않게 하기
위해서다(원칙 V).

이 버전(`"1.0.0"`)의 칸은 `format_version`, `eval_set`, `config`, `index`, `stages`, `rows`, `meta`,
유형 표지별 지표 `by_tag`, 필터가 붙은 질의의 지표 `filtered`, 놓친 질의 `misses`와 그 까닭의 수
`miss_counts`, 사람 판정의 수 `human_causes`, `llm`과, 전체 실행(`stages`가 리랭크 뒤로
끝난다)에서만 `score_distribution`이다. 빠른 실행의 보고서에는 `score_distribution` 칸이 없다.
`llm`은 판정 파일로 센 참고 숫자와 빠진 정답 후보(식별자로만)의 목록이고, 숫자를 낼 수 없으면
`null`이며 까닭이 형제 칸 `llm_unavailable`에 든다. 추론 기록은 그 칸을 받는 티켓이 같은 버전에서
더한다(칸을 더하는 것은 버전을 올리지 않는다).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from rag_engine.app.eval_breakdown import (
    FilteredRow,
    MissCounts,
    MissRow,
    TagRow,
    filtered_rows,
    human_cause_counts,
    miss_counts,
    miss_rows,
    tag_rows,
)
from rag_engine.app.eval_judgments import LlmNumbers, LlmUnavailable
from rag_engine.app.eval_metrics import StageMetrics, aggregate
from rag_engine.app.eval_run import EvalRunResult, IndexSummary
from rag_engine.app.eval_score_distribution import ScoreDistribution, build_score_distribution
from rag_engine.app.eval_stages import Stage
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.eval_set import EvalConfig, EvalSet, config_values

REPORT_FORMAT_VERSION: Final = "1.0.0"
_METRIC_DIGITS: Final = 3
_METRIC_HEADER: Final = (
    "질의",
    "적중률@1",
    "@3",
    "@5",
    "@10",
    "MRR",
    "재현율",
    "nDCG@10",
    "nDCG 잘림",
    "정답 문서 비율@10",
)


@dataclass(frozen=True, slots=True)
class ReportRow:
    """질의 목록과 단계 하나의 줄."""

    query_list: str
    stage: Stage
    metrics: StageMetrics


@dataclass(frozen=True, slots=True)
class RecordsSummary:
    """이번 실행이 추론 기록에서 읽은 열쇠의 수와 새로 계산한 열쇠의 수, 값이 나온 기록 파일마다의
    sha256이다(묶음 폴더 기준 경로 → 16진 소문자 글). `run`이 읽지 않는 조각 임베딩 기록 파일도
    디스크에 있으면 그 해시를 싣는다(`compare`가 견준다). 다만 `records.json`이 없어 기록을 읽지
    못하는 `read`는 어느 파일의 해시도 싣지 않는다. 기록을 쓰지 않은 실행(`--records off`)은 기록
    계층을 거치지 않아 두 수를 세지 않으므로 0이고 파일이 없다."""

    read: int
    computed: int
    files: Mapping[str, str]


NO_RECORDS: Final = RecordsSummary(read=0, computed=0, files={})


@dataclass(frozen=True, slots=True)
class EvalReport:
    set_name: str
    set_format_version: str
    content_hash: str
    documents: int
    questions: int
    queries: int
    config: EvalConfig
    index: IndexSummary
    stages: tuple[Stage, ...]
    rows: tuple[ReportRow, ...]
    by_tag: tuple[TagRow, ...]
    filtered: tuple[FilteredRow, ...]
    misses: tuple[MissRow, ...]
    miss_counts: MissCounts
    human_causes: dict[str, int]
    run_at: datetime
    commit: str | None
    llm: LlmNumbers | LlmUnavailable
    score_distribution: ScoreDistribution | None = None
    records: RecordsSummary = NO_RECORDS


def build_report(
    eval_set: EvalSet,
    result: EvalRunResult,
    *,
    content_hash: str,
    stages: Sequence[Stage],
    run_at: datetime,
    commit: str | None,
    llm: LlmNumbers | LlmUnavailable,
    records: RecordsSummary = NO_RECORDS,
) -> EvalReport:
    """`stages`의 마지막 단계(빠른 실행은 합친 뒤, 전체 실행은 리랭크 뒤)가 유형 표지와 필터 질의의
    지표를 재는 단계다."""
    last = stages[-1]
    rows: list[ReportRow] = []
    for query_list in eval_set.query_lists:
        for stage in stages:
            scores = [
                outcome.score(stage)
                for outcome in result.outcomes
                if outcome.query_list == query_list.name
            ]
            metrics = aggregate(scores)
            if metrics is not None:
                rows.append(ReportRow(query_list.name, stage, metrics))
    return EvalReport(
        set_name=eval_set.name,
        set_format_version=eval_set.format_version,
        content_hash=content_hash,
        documents=len(eval_set.documents),
        questions=len(eval_set.evidence),
        queries=sum(len(query_list.queries) for query_list in eval_set.query_lists),
        config=eval_set.config,
        index=result.index,
        stages=tuple(stages),
        rows=tuple(rows),
        by_tag=tuple(tag_rows(eval_set, result.outcomes, last)),
        filtered=tuple(filtered_rows(result.outcomes, last)),
        misses=tuple(miss_rows(result.outcomes)),
        miss_counts=miss_counts(result.outcomes),
        human_causes=human_cause_counts(eval_set),
        run_at=run_at,
        commit=commit,
        score_distribution=(
            build_score_distribution(result.outcomes) if Stage.RERANK in stages else None
        ),
        llm=llm,
        records=records,
    )


def report_json(report: EvalReport) -> dict[str, JsonValue]:
    values = _report_values(report)
    if report.score_distribution is not None:
        values["score_distribution"] = _distribution_json(report.score_distribution)
    return values


def _llm_json(llm: LlmNumbers | LlmUnavailable) -> dict[str, JsonValue]:
    """`llm` 칸과 까닭 칸. 숫자를 낼 수 없으면 `llm`이 `null`이고 `llm_unavailable`이 까닭이다."""
    if isinstance(llm, LlmUnavailable):
        return {"llm": None, "llm_unavailable": llm.reason}
    return {
        "llm": {
            "pairs": llm.pairs,
            "judged": llm.judged,
            "relevant_rate": llm.relevant_rate,
            "agreement_rate": llm.agreement_rate,
            "unjudged_rate": llm.unjudged_rate,
            "missing_candidates": [
                {
                    "query_list": item.query_list,
                    "evidence_id": item.evidence_id,
                    "document": item.document,
                    "ordinal": item.ordinal,
                }
                for item in llm.missing_candidates
            ],
        }
    }


def _distribution_json(distribution: ScoreDistribution) -> dict[str, JsonValue]:
    return {
        "queries": distribution.queries,
        "bins": [
            {
                "lower": bin_.lower,
                "upper": bin_.upper,
                "reached": bin_.reached,
                "not_reached": bin_.not_reached,
            }
            for bin_ in distribution.bins
        ],
        "thresholds": [
            {
                "min_score": row.min_score,
                "hit_at_5": row.hit_at_5,
                "hit_at_10": row.hit_at_10,
                "empty_rate": row.empty_rate,
                "mean_kept": row.mean_kept,
            }
            for row in distribution.thresholds
        ],
    }


def _report_values(report: EvalReport) -> dict[str, JsonValue]:
    elements = report.index.elements
    return {
        "format_version": REPORT_FORMAT_VERSION,
        "eval_set": {
            "name": report.set_name,
            "format_version": report.set_format_version,
            "content_hash": report.content_hash,
            "documents": report.documents,
            "questions": report.questions,
            "queries": report.queries,
        },
        "config": config_values(report.config),
        "index": {
            "schema_version": elements.schema_version,
            "embedding_model": elements.embedding_model,
            "embedding_dimensions": elements.embedding_dimensions,
            "chunking_hash": elements.chunking_hash,
            "tokenizer_version": elements.tokenizer_version,
            "chunks": report.index.chunks,
        },
        "stages": [stage.value for stage in report.stages],
        "rows": [_row_json(row) for row in report.rows],
        "by_tag": [_tag_json(row) for row in report.by_tag],
        "filtered": [_filtered_json(row) for row in report.filtered],
        "misses": [_miss_json(row) for row in report.misses],
        "miss_counts": {
            "missed": report.miss_counts.missed,
            "causes": {cause.value: n for cause, n in report.miss_counts.causes.items()},
            "zero_overlap": report.miss_counts.zero_overlap,
        },
        "human_causes": dict(report.human_causes),
        **_llm_json(report.llm),
        "records": {
            "read": report.records.read,
            "computed": report.records.computed,
            "files": dict(sorted(report.records.files.items())),
        },
        "meta": {"run_at": report.run_at.isoformat(), "commit": report.commit},
    }


def _metrics_json(metrics: StageMetrics) -> dict[str, JsonValue]:
    return {
        "queries": metrics.queries,
        "hit_at_1": metrics.hit_at_1,
        "hit_at_3": metrics.hit_at_3,
        "hit_at_5": metrics.hit_at_5,
        "hit_at_10": metrics.hit_at_10,
        "mrr": metrics.mrr,
        "recall": metrics.recall,
        "ndcg_at_10": metrics.ndcg_at_10,
        "ndcg_truncated": metrics.ndcg_truncated,
        "expected_document_ratio_at_10": metrics.expected_document_ratio_at_10,
    }


def _row_json(row: ReportRow) -> dict[str, JsonValue]:
    return {"query_list": row.query_list, "stage": row.stage.value, **_metrics_json(row.metrics)}


def _tag_json(row: TagRow) -> dict[str, JsonValue]:
    return {
        "query_list": row.query_list,
        "tag": row.tag,
        "stage": row.stage.value,
        **_metrics_json(row.metrics),
    }


def _filtered_json(row: FilteredRow) -> dict[str, JsonValue]:
    return {
        "query_list": row.query_list,
        "stage": row.stage.value,
        **_metrics_json(row.metrics),
        "vector_short": row.vector_short,
        "vector_short_rate": row.vector_short_rate,
    }


def _miss_json(row: MissRow) -> dict[str, JsonValue]:
    return {
        "query_list": row.query_list,
        "evidence_id": row.evidence_id,
        "cause": row.cause.value,
        "word_overlap": row.word_overlap,
    }


def report_markdown(report: EvalReport) -> str:
    """`report_json`과 같은 값을 표로 옮긴다."""
    lines = [
        f"# 검색 평가 보고서: {report.set_name}",
        "",
        f"- 보고서 버전: {REPORT_FORMAT_VERSION}",
        f"- 묶음 버전: {report.set_format_version}, 내용 해시: `{report.content_hash}`",
        f"- 문서 {report.documents}개, 질문 {report.questions}개, 질의 {report.queries}개",
        f"- 실행 시각: {report.run_at.isoformat()}, 커밋: {report.commit or '없음'}",
        f"- 잰 단계: {', '.join(stage.value for stage in report.stages)}",
        "",
        "## 구성",
        "",
        *_table(
            ("칸", "값"),
            [(name, _cell(value)) for name, value in config_values(report.config).items()],
        ),
        "",
        "## 색인",
        "",
        *_table(("칸", "값"), _index_rows(report)),
    ]
    for name in dict.fromkeys(row.query_list for row in report.rows):
        lines += ["", f"## 질의 목록 `{name}`", ""]
        lines += _table(
            ("단계", *_METRIC_HEADER),
            [
                (row.stage.value, *_metric_values(row.metrics))
                for row in report.rows
                if row.query_list == name
            ],
        )
    lines += _breakdown_markdown(report)
    lines += _llm_markdown(report.llm)
    if report.score_distribution is not None:
        lines += _distribution_markdown(report.score_distribution)
    lines += _records_markdown(report.records)
    return "\n".join(lines) + "\n"


def _llm_markdown(llm: LlmNumbers | LlmUnavailable) -> list[str]:
    """LLM 관련성 판정의 참고 숫자. 숫자를 낼 수 없으면 까닭 한 줄이다."""
    lines = ["", "## LLM 관련성 판정(참고 숫자)", ""]
    if isinstance(llm, LlmUnavailable):
        return [*lines, f"숫자가 없다: {llm.reason}"]
    lines += _table(
        ("칸", "값"),
        [
            ("마지막 단계의 상위 10개 조합", str(llm.pairs)),
            ("그 가운데 판정이 있는 조합", str(llm.judged)),
            ("LLM이 관련 있다고 본 비율", _optional_number(llm.relevant_rate)),
            (
                "기대 근거에 닿은 조각을 LLM도 관련 있다고 본 비율",
                _optional_number(llm.agreement_rate),
            ),
            ("판정 없음의 비율(분모는 조합 전체)", _number(llm.unjudged_rate)),
        ],
    )
    lines += [
        "",
        f"빠진 정답 후보 {len(llm.missing_candidates)}건"
        ": 기대 근거에 없는데 LLM이 관련 있다고 본 조각이다.",
    ]
    if llm.missing_candidates:
        lines += [""]
        lines += _table(
            ("질의 목록", "기대 근거", "문서", "조각 순번"),
            [
                (f"`{item.query_list}`", item.evidence_id, item.document, str(item.ordinal))
                for item in llm.missing_candidates
            ],
        )
    return lines


def _optional_number(value: float | None) -> str:
    return "없음" if value is None else _number(value)


def _breakdown_markdown(report: EvalReport) -> list[str]:
    """유형 표지, 필터 질의, 놓친 질의, 사람 판정의 구역. 지표는 마지막 단계(`stages`의 끝)
    값이다."""
    last = report.stages[-1].value
    lines = ["", f"## 유형 표지별 지표 (단계 {last})", ""]
    lines += _table(
        ("질의 목록", "표지", *_METRIC_HEADER),
        [(row.query_list, row.tag, *_metric_values(row.metrics)) for row in report.by_tag],
    )
    lines += ["", f"## 필터가 붙은 질의 (단계 {last})", ""]
    lines += _table(
        ("질의 목록", *_METRIC_HEADER, "벡터 후보가 모자란 질의", "모자란 비율"),
        [
            (
                row.query_list,
                *_metric_values(row.metrics),
                str(row.vector_short),
                _number(row.vector_short_rate),
            )
            for row in report.filtered
        ],
    )
    counts = report.miss_counts
    lines += ["", f"## 놓친 질의 {counts.missed}개", ""]
    lines += _table(
        ("탈락 지점", "질의 수"),
        [(cause.value, str(count)) for cause, count in counts.causes.items()],
    )
    lines += ["", f"낱말 겹침이 0인 놓친 질의: {counts.zero_overlap}개", ""]
    lines += _table(
        ("질의 목록", "기대 근거", "탈락 지점", "낱말 겹침"),
        [
            (
                row.query_list,
                row.evidence_id,
                row.cause.value,
                "없음" if row.word_overlap is None else _number(row.word_overlap),
            )
            for row in report.misses
        ],
    )
    lines += ["", "## 사람 판정 (확인된 줄만)", ""]
    lines += _table(("까닭", "수"), [(cause, str(n)) for cause, n in report.human_causes.items()])
    return lines


def _records_markdown(records: RecordsSummary) -> list[str]:
    """추론 기록의 읽은 수와 새로 계산한 수, 기록 파일마다의 sha256."""
    lines = [
        "",
        "## 추론 기록",
        "",
        *_table(
            ("칸", "값"),
            [("읽은 수", str(records.read)), ("새로 계산한 수", str(records.computed))],
        ),
    ]
    if records.files:
        lines += ["", *_table(("기록 파일", "sha256"), sorted(records.files.items()))]
    return lines


def _distribution_markdown(distribution: ScoreDistribution) -> list[str]:
    """점수 분포의 두 표. 구간별 조각 수와 문턱별 지표다."""
    return [
        "",
        f"## 리랭크 점수 분포 (질의 {distribution.queries}개)",
        "",
        "구간별 조각 수: 합친 뒤의 후보 전부를 기대 근거에 닿았는지로 가른다.",
        "",
        *_table(
            ("구간", "닿음", "닿지 않음"),
            [
                (
                    f"{_number(bin_.lower)}~{_number(bin_.upper)}",
                    str(bin_.reached),
                    str(bin_.not_reached),
                )
                for bin_ in distribution.bins
            ],
        ),
        "",
        "문턱별 지표: 문턱 이상의 점수를 가진 조각만 남긴다.",
        "",
        *_table(
            ("문턱", "적중률@5", "적중률@10", "빈 질의의 비율", "남는 조각 수의 평균"),
            [
                (
                    _number(row.min_score),
                    _number(row.hit_at_5),
                    _number(row.hit_at_10),
                    _number(row.empty_rate),
                    _number(row.mean_kept),
                )
                for row in distribution.thresholds
            ],
        ),
    ]


def _index_rows(report: EvalReport) -> list[tuple[str, str]]:
    elements = report.index.elements
    return [
        ("schema_version", str(elements.schema_version)),
        ("embedding_model", elements.embedding_model),
        ("embedding_dimensions", str(elements.embedding_dimensions)),
        ("chunking_hash", elements.chunking_hash),
        ("tokenizer_version", elements.tokenizer_version),
        ("chunks", str(report.index.chunks)),
    ]


def _metric_values(metrics: StageMetrics) -> tuple[str, ...]:
    return (
        str(metrics.queries),
        *(
            _number(value)
            for value in (
                metrics.hit_at_1,
                metrics.hit_at_3,
                metrics.hit_at_5,
                metrics.hit_at_10,
                metrics.mrr,
                metrics.recall,
                metrics.ndcg_at_10,
            )
        ),
        str(metrics.ndcg_truncated),
        _number(metrics.expected_document_ratio_at_10),
    )


def _number(value: float) -> str:
    return f"{value:.{_METRIC_DIGITS}f}"


def _cell(value: JsonValue) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{key}={_cell(item)}" for key, item in value.items())
    return str(value)


def _table(header: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
        *("| " + " | ".join(cells) + " |" for cells in rows),
    ]
