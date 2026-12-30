// 질의 하나의 "단계별" 보기(eval-screen 그려 둔 보드 miss, miss-m). 넓은 화면은 단계를 나란히 놓고, 누른 조각의 글을 기대
// 근거가 든 조각의 글 옆에 보인다. 좁은 화면은 단계를 하나씩 골라 조각을 늘어놓고 줄마다 글을 펼친다. 서버 요청은 모른다.

import { Alert } from "@rag-engine/ui";
import { useId, useState } from "react";
import type { RunHit, RunQuery } from "../../api/evaluations/runs";
import {
  evidenceBeyondTop,
  evidencePlaceText,
  evidenceRank,
  isEvidenceHit,
  mainEvidenceHit,
  measuredStages,
  rankIn,
  scoreText,
  SHORT_STAGE,
  stageTop,
  hasNoMatchingChunk,
} from "../../format/evaluationQueryResult";
import {
  finalStage,
  type MeasuredStage,
  rankText,
  STAGE_LABEL,
} from "../../format/evaluationResults";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { SegmentedButtons } from "../molecules/SegmentedButtons";
import {
  DocumentName,
  EvidenceBadge,
  HitText,
  NO_MATCHING_TEXT,
  SectionPath,
} from "./EvaluationQueryParts";

export interface QueryHitsProps {
  readonly query: RunQuery;
  readonly hits: readonly RunHit[];
  /** 리랭크까지 잰 실행인지. */
  readonly rerank: boolean;
}

/** 조각의 점수. 그 단계에 든 조각만 부른다. */
function scoreOf(hit: RunHit, stage: MeasuredStage): string {
  const place = hit.stages[stage];
  return place === undefined ? "" : scoreText(stage, place.score);
}

/** 그 단계의 순위. 위쪽 10개 밖이면 "10위 밖"이다. */
function Rank({ hit, stage }: { readonly hit: RunHit; readonly stage: MeasuredStage }) {
  return (
    <span className="whitespace-nowrap font-mono text-mono font-medium">
      {rankText(rankIn(hit, stage))}
    </span>
  );
}

/** 고른 조각. 다시 읽으면 조각 객체가 새로 오므로 `hits` 안의 자리로 기억한다(서버는 조각을 늘 같은 차례로 낸다). */
interface Chosen {
  readonly stage: MeasuredStage;
  readonly index: number;
}

/** 처음에 견줄 조각. 마지막 단계에서 기대 근거가 아닌 첫 조각이고, 그런 것이 없으면 그 단계의 첫 조각이다. */
function firstChoice(hits: readonly RunHit[], rerank: boolean): Chosen | null {
  const stage = finalStage(rerank);
  const top = stageTop(hits, stage);
  const hit = top.find((item) => !isEvidenceHit(item)) ?? top[0];
  return hit === undefined ? null : { stage, index: hits.indexOf(hit) };
}

function TextPanel({ title, hit }: { readonly title: string; readonly hit: RunHit | null }) {
  return (
    <div
      role="group"
      aria-label={title}
      className="flex min-w-0 flex-1 flex-col gap-1 rounded-l border border-border bg-bg-raised p-4"
    >
      <span className="text-small text-text-muted">{title}</span>
      {hit === null ? (
        <p className="m-0 text-body">{NO_MATCHING_TEXT}</p>
      ) : (
        <>
          <span className="font-medium">
            <DocumentName hit={hit} />
          </span>
          <SectionPath hit={hit} />
          <HitText hit={hit} />
        </>
      )}
    </div>
  );
}

function Column({
  query,
  hits,
  stage,
  chosen,
  onChoose,
}: {
  readonly query: RunQuery;
  readonly hits: readonly RunHit[];
  readonly stage: MeasuredStage;
  readonly chosen: RunHit | null;
  readonly onChoose: (choice: Chosen) => void;
}) {
  const top = stageTop(hits, stage);
  return (
    <section aria-label={STAGE_LABEL[stage]} className="flex min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-2 pb-2">
        <h3 className="m-0 text-body font-semibold">{STAGE_LABEL[stage]}</h3>
        <span className="text-small text-text-muted">{evidencePlaceText(query, hits, stage)}</span>
      </div>
      <ol className="m-0 flex list-none flex-col gap-1 p-0">
        {top.map((hit, index) => (
          <li key={index}>
            <button
              type="button"
              aria-pressed={chosen === hit}
              onClick={() => {
                onChoose({ stage, index: hits.indexOf(hit) });
              }}
              className={`flex w-full min-w-0 cursor-pointer flex-col gap-1 rounded-m border p-2 text-left hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-focus-ring ${
                isEvidenceHit(hit) ? "border-accent bg-bg-selected" : "border-transparent"
              }`}
            >
              <span className="flex items-center justify-between gap-2">
                <Rank hit={hit} stage={stage} />
                <span className="font-mono text-small text-text-muted">{scoreOf(hit, stage)}</span>
              </span>
              <span className="text-body wrap-anywhere">{hit.document_name}</span>
              <SectionPath hit={hit} />
              <EvidenceBadge hit={hit} />
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** 넓은 화면의 단계별 보기. */
export function StageColumns({ query, hits, rerank }: QueryHitsProps) {
  const titleId = useId();
  const textId = useId();
  const stages = measuredStages(rerank);
  const [chosen, setChosen] = useState<Chosen | null>(() => firstChoice(hits, rerank));
  const evidence = mainEvidenceHit(hits, rerank);
  const compared = chosen === null ? undefined : hits[chosen.index];
  // 위에 보이는 조각 말고도, 어느 단계의 위쪽에도 없는 기대 근거 조각은 여기서만 글을 볼 수 있다.
  const beyond = evidenceBeyondTop(hits, rerank).filter((hit) => hit !== evidence);
  return (
    <>
      <section aria-labelledby={titleId} className="flex flex-col gap-3">
        <div className="flex flex-col gap-1">
          <h2 id={titleId} className="m-0 text-body font-semibold">
            단계마다 위쪽 10개
          </h2>
          <p className="m-0 text-small text-text-muted">
            조각을 누르면 그때 검색한 글을 아래에서 견줍니다.
          </p>
        </div>
        <ScrollRegion label="단계별 순위">
          <div className={`grid min-w-content gap-4 p-3 ${rerank ? "grid-cols-4" : "grid-cols-3"}`}>
            {stages.map((stage) => (
              <Column
                key={stage}
                query={query}
                hits={hits}
                stage={stage}
                chosen={chosen?.stage === stage ? (compared ?? null) : null}
                onChoose={setChosen}
              />
            ))}
          </div>
        </ScrollRegion>
      </section>
      <section aria-labelledby={textId} className="flex flex-col gap-3">
        <h2 id={textId} className="m-0 text-body font-semibold">
          조각의 글
        </h2>
        <div className="grid gap-6 @split:grid-cols-2 @split:items-start">
          <TextPanel
            title="기대 근거가 든 조각"
            hit={hasNoMatchingChunk(query) ? null : evidence}
          />
          {chosen === null || compared === undefined ? null : (
            <TextPanel
              title={`고른 조각, ${STAGE_LABEL[chosen.stage]} ${rankText(compared.stages[chosen.stage]?.rank ?? null)}`}
              hit={compared}
            />
          )}
          {beyond.map((hit) => (
            <TextPanel key={hits.indexOf(hit)} title="기대 근거가 든 조각" hit={hit} />
          ))}
        </div>
      </section>
    </>
  );
}

/** 줄 하나. 순위와 점수와 이름이 늘 보이고 글은 펼쳐 읽는다. */
export function HitRow({
  hit,
  stage,
  initiallyOpen,
}: {
  readonly hit: RunHit;
  readonly stage: MeasuredStage;
  readonly initiallyOpen: boolean;
}) {
  const [open, setOpen] = useState(initiallyOpen);
  return (
    <li
      className={`flex min-w-0 flex-col gap-2 rounded-m border bg-bg p-3 ${
        isEvidenceHit(hit) ? "border-accent" : "border-border"
      }`}
    >
      <div className="flex items-start gap-2">
        <Rank hit={hit} stage={stage} />
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="flex flex-wrap items-center gap-2">
            <DocumentName hit={hit} />
            <EvidenceBadge hit={hit} />
          </span>
          <SectionPath hit={hit} />
        </span>
        <span className="font-mono text-small text-text-muted">{scoreOf(hit, stage)}</span>
      </div>
      <TextToggle
        name={hit.document_name}
        open={open}
        onToggle={() => {
          setOpen(!open);
        }}
      />
      {open ? <HitText hit={hit} /> : null}
    </li>
  );
}

/** 글을 펼치고 접는 단추. */
export function TextToggle({
  name,
  open,
  onToggle,
}: {
  readonly name: string;
  readonly open: boolean;
  readonly onToggle: () => void;
}) {
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-label={`${name}의 ${open ? "글 접기" : "글 보기"}`}
      onClick={onToggle}
      className="cursor-pointer self-start py-1 text-small text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring"
    >
      {open ? "글 접기" : "글 보기"}
    </button>
  );
}

/** 좁은 화면의 단계별 보기. */
export function StageList({ query, hits, rerank }: QueryHitsProps) {
  const titleId = useId();
  const stages = measuredStages(rerank);
  const [stage, setStage] = useState<MeasuredStage>(() => finalStage(rerank));
  const missing = hasNoMatchingChunk(query);
  const outside = evidenceRank(hits, stage) === null;
  const beyond = evidenceBeyondTop(hits, rerank);
  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id={titleId} className="m-0 text-body font-semibold">
          단계마다 위쪽 10개
        </h2>
        <p className="m-0 text-small text-text-muted">
          단추의 아래 줄은 기대 근거가 든 조각의 순위입니다.
        </p>
      </div>
      <SegmentedButtons
        label="단계"
        fill
        value={stage}
        options={stages.map((item) => ({
          value: item,
          label: SHORT_STAGE[item],
          note: missing ? "없음" : rankText(evidenceRank(hits, item)),
        }))}
        onChange={setStage}
      />
      {missing ? (
        <Alert tone="warning" title="맞는 조각이 색인에 없습니다">
          기대 근거가 어느 조각에도 온전히 들지 않았습니다.
        </Alert>
      ) : outside ? (
        <Alert tone="warning" title="기대 근거가 10위 밖입니다">
          이 단계의 위쪽 10개에 기대 근거가 든 조각이 없습니다.
        </Alert>
      ) : null}
      <ol className="m-0 flex list-none flex-col gap-2 p-0">
        {stageTop(hits, stage).map((hit, index) => (
          <HitRow
            key={`${stage}-${String(index)}`}
            hit={hit}
            stage={stage}
            initiallyOpen={isEvidenceHit(hit)}
          />
        ))}
      </ol>
      {beyond.length === 0 ? null : (
        <ul aria-label="기대 근거가 든 조각" className="m-0 flex list-none flex-col gap-2 p-0">
          {beyond.map((hit) => (
            <HitRow key={hits.indexOf(hit)} hit={hit} stage={stage} initiallyOpen />
          ))}
        </ul>
      )}
    </section>
  );
}
