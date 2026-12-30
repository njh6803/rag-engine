// 질의 하나의 "조각별" 보기(eval-screen 그려 둔 보드 miss-piece, miss-m-piece). 조각마다 한 줄에 단계의 순위와 점수를 나란히
// 두고, 기대 근거가 든 조각을 맨 위에 둔다. 그 아래는 고른 단계의 위쪽 10개이고, 다른 단계에만 있던 조각은 단추를 눌러 본다.
// 좁은 화면은 같은 조각을 카드로 쌓는다. 서버 요청은 모른다.

import { type MouseEvent, useId, useState } from "react";
import type { RunHit } from "../../api/evaluations/runs";
import {
  isEvidenceHit,
  measuredStages,
  pieceRows,
  rankIn,
  scoreText,
  SHORT_STAGE,
} from "../../format/evaluationQueryResult";
import {
  finalStage,
  type MeasuredStage,
  rankText,
  STAGE_LABEL,
} from "../../format/evaluationResults";
import { count } from "../../format/time";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { SelectField } from "../molecules/SelectField";
import { DocumentName, EvidenceBadge, HitText, SectionPath } from "./EvaluationQueryParts";
import { type QueryHitsProps, TextToggle } from "./EvaluationQueryStages";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2 align-top";
const LINK_BUTTON =
  "cursor-pointer self-start py-1 text-body text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring";

/**
 * 처음에 글을 펼쳐 두는 조각. 기대 근거가 든 조각이고, 넓은 화면은 견줄 그 아래의 첫 조각도 편다. 다시 읽으면 조각 객체가
 * 새로 오므로 `hits` 안의 자리로 기억한다(서버는 조각을 늘 같은 차례로 낸다).
 */
function openAtFirst(
  hits: readonly RunHit[],
  rows: readonly RunHit[],
  withOther: boolean,
): ReadonlySet<number> {
  const other = withOther ? rows.find((hit) => !isEvidenceHit(hit)) : undefined;
  const open = [...rows.filter(isEvidenceHit), ...(other === undefined ? [] : [other])];
  return new Set(open.map((hit) => hits.indexOf(hit)));
}

interface PieceState {
  readonly rows: readonly RunHit[];
  readonly hidden: number;
  readonly isOpen: (hit: RunHit) => boolean;
  readonly toggle: (hit: RunHit) => void;
  readonly showOthers: () => void;
}

function usePieces(hits: readonly RunHit[], order: MeasuredStage, withOther: boolean): PieceState {
  const { rows, others } = pieceRows(hits, order);
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState(() => openAtFirst(hits, rows, withOther));
  return {
    rows: all ? [...rows, ...others] : rows,
    hidden: all ? 0 : others.length,
    isOpen: (hit) => open.has(hits.indexOf(hit)),
    toggle: (hit) => {
      const index = hits.indexOf(hit);
      setOpen((current) => {
        const next = new Set(current);
        if (!next.delete(index)) {
          next.add(index);
        }
        return next;
      });
    },
    showOthers: () => {
      setAll(true);
    },
  };
}

function Others({ pieces }: { readonly pieces: PieceState }) {
  return pieces.hidden === 0 ? null : (
    <button type="button" onClick={pieces.showOthers} className={LINK_BUTTON}>
      {`다른 단계에만 있던 조각 ${count(pieces.hidden)}개 보기`}
    </button>
  );
}

/** 그 단계의 순위와 점수. 위쪽 10개 밖이면 그렇게만 적는다. */
function Place({ hit, stage }: { readonly hit: RunHit; readonly stage: MeasuredStage }) {
  const rank = rankIn(hit, stage);
  const score = hit.stages[stage]?.score;
  if (rank === null || score === undefined) {
    return <span className="whitespace-nowrap text-small text-text-muted">{rankText(null)}</span>;
  }
  return (
    <span className="flex flex-col">
      <span className="whitespace-nowrap font-mono text-mono font-medium">{rankText(rank)}</span>
      <span className="font-mono text-small text-text-muted">{scoreText(stage, score)}</span>
    </span>
  );
}

function PieceHead({ hit }: { readonly hit: RunHit }) {
  return (
    <span className="flex min-w-0 flex-col gap-1">
      <span className="flex flex-wrap items-center gap-2">
        <DocumentName hit={hit} />
        <EvidenceBadge hit={hit} />
      </span>
      <SectionPath hit={hit} />
    </span>
  );
}

/** 줄의 빈 곳을 눌러도 글을 펼친다. 줄 안의 링크와 단추는 제 일을 하고, 글은 눌러 골라 복사할 수 있게 둔다. */
function onRow(event: MouseEvent<HTMLTableRowElement>, toggle: () => void): void {
  if (event.target instanceof Element && event.target.closest("a, button, p") === null) {
    toggle();
  }
}

function orderOptions(stages: readonly MeasuredStage[]) {
  return [...stages]
    .reverse()
    .map((stage) => ({ value: stage, label: `${STAGE_LABEL[stage]} 순위` }));
}

/** 넓은 화면의 조각별 보기. */
export function PieceTable({ hits, rerank }: QueryHitsProps) {
  const titleId = useId();
  const stages = measuredStages(rerank);
  const [order, setOrder] = useState<MeasuredStage>(() => finalStage(rerank));
  const pieces = usePieces(hits, order, true);
  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 id={titleId} className="m-0 text-body font-semibold">
            단계마다 조각의 순위와 점수
          </h2>
          <p className="m-0 text-small text-text-muted">
            {`기대 근거가 든 조각을 맨 위에 두고, 그 아래에 ${STAGE_LABEL[order]} 위쪽 10개를 보입니다. 줄을 누르면 그때 검색한 글이 펼쳐집니다.`}
          </p>
        </div>
        <SelectField
          label="늘어놓는 차례"
          hideLabel
          value={order}
          options={orderOptions(stages)}
          onChange={(value) => {
            const next = stages.find((stage) => stage === value);
            if (next !== undefined) {
              setOrder(next);
            }
          }}
        />
      </div>
      <ScrollRegion label="조각의 순위 표">
        <table
          aria-label="단계마다 조각의 순위와 점수"
          className="w-full min-w-content border-collapse text-table"
        >
          <thead>
            <tr className="border-b border-border bg-bg">
              <th scope="col" className={`${HEAD} text-left`}>
                조각
              </th>
              {stages.map((stage) => (
                <th key={stage} scope="col" className={`${HEAD} text-right`}>
                  {STAGE_LABEL[stage]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {pieces.rows.map((hit) => (
              <tr
                key={hits.indexOf(hit)}
                onClick={(event) => {
                  onRow(event, () => {
                    pieces.toggle(hit);
                  });
                }}
                className={`cursor-pointer border-b border-border last:border-b-0 ${isEvidenceHit(hit) ? "bg-bg-selected" : ""}`}
              >
                <td className={`${CELL} w-1/2`}>
                  <div className="flex min-w-0 flex-col gap-1">
                    <PieceHead hit={hit} />
                    <TextToggle
                      name={hit.document_name}
                      open={pieces.isOpen(hit)}
                      onToggle={() => {
                        pieces.toggle(hit);
                      }}
                    />
                    {pieces.isOpen(hit) ? <HitText hit={hit} /> : null}
                  </div>
                </td>
                {stages.map((stage) => (
                  <td key={stage} className={`${CELL} text-right`}>
                    <Place hit={hit} stage={stage} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollRegion>
      <Others pieces={pieces} />
    </section>
  );
}

/** 좁은 화면의 조각별 보기. */
export function PieceCards({ hits, rerank }: QueryHitsProps) {
  const titleId = useId();
  const stages = measuredStages(rerank);
  const order = finalStage(rerank);
  const pieces = usePieces(hits, order, false);
  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id={titleId} className="m-0 text-body font-semibold">
          조각마다의 순위
        </h2>
        <p className="m-0 text-small text-text-muted">
          {`기대 근거가 든 조각이 맨 위이고, 그 아래는 ${STAGE_LABEL[order]} 순위대로입니다.`}
        </p>
      </div>
      <ul aria-label="조각마다의 순위" className="m-0 flex list-none flex-col gap-2 p-0">
        {pieces.rows.map((hit) => (
          <li
            key={hits.indexOf(hit)}
            className={`flex min-w-0 flex-col gap-2 rounded-m border bg-bg p-3 ${
              isEvidenceHit(hit) ? "border-accent" : "border-border"
            }`}
          >
            <PieceHead hit={hit} />
            <TextToggle
              name={hit.document_name}
              open={pieces.isOpen(hit)}
              onToggle={() => {
                pieces.toggle(hit);
              }}
            />
            {pieces.isOpen(hit) ? <HitText hit={hit} /> : null}
            <dl className="m-0 flex flex-wrap justify-between gap-2">
              {stages.map((stage) => (
                <div key={stage} className="flex flex-col">
                  <dt className="text-small text-text-muted">{SHORT_STAGE[stage]}</dt>
                  <dd className="m-0">
                    <Place hit={hit} stage={stage} />
                  </dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
      <Others pieces={pieces} />
    </section>
  );
}
