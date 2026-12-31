// 비교 화면의 표(eval-screen 명세 "비교", 그려 둔 보드 compare). 달라진 조건, 지표, 문체와 꼬리표마다의 적중률@5다. 지표는 두
// 실행에 함께 든 질의로만 다시 계산한 값이다.

import type { ReactNode } from "react";
import type { Comparison, MetricsComparison } from "../../api/evaluations/runs";
import {
  conditionLabel,
  conditionValue,
  runColumn,
  sameSentence,
} from "../../format/evaluationComparison";
import { STYLE_LABEL } from "../../format/evaluations";
import { type Against, Delta } from "../molecules/Delta";
import { ScrollRegion } from "../molecules/ScrollRegion";

export const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
export const CELL = "px-3 py-2";

/** 지표 표의 줄. 정답 문서 비율@10은 결과 화면의 단계 표와 같은 이름이다. */
const METRIC_ROWS = [
  { key: "hit_at_1", label: "적중률@1" },
  { key: "hit_at_5", label: "적중률@5" },
  { key: "hit_at_10", label: "적중률@10" },
  { key: "mrr", label: "MRR" },
  { key: "recall", label: "재현율@10" },
  { key: "ndcg_at_10", label: "nDCG@10" },
  { key: "expected_document_ratio_at_10", label: "정답 문서 비율@10" },
] as const;

/** 왼쪽이 기준 실행이 아니면 화살표가 견준 상대는 왼쪽 평가다. */
function againstOf(comparison: Comparison): Against {
  return comparison.left.is_baseline ? "기준" : "왼쪽";
}

function Table({
  label,
  first,
  comparison,
  children,
}: {
  readonly label: string;
  readonly first: string;
  readonly comparison: Comparison;
  readonly children: ReactNode;
}) {
  const { left, right } = comparison;
  return (
    <ScrollRegion label={`${label} 표`}>
      <table aria-label={label} className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <th scope="col" className={`${HEAD} text-left`}>
              {first}
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              {runColumn(left, right)}
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              {runColumn(right, left)}
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              차이
            </th>
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </ScrollRegion>
  );
}

function Row({
  name,
  left,
  right,
  delta,
  against,
}: {
  readonly name: string;
  readonly left: number;
  readonly right: number;
  readonly delta: number;
  readonly against: Against;
}) {
  return (
    <tr className="border-b border-border last:border-b-0">
      <th scope="row" className={`${CELL} whitespace-nowrap text-left font-regular`}>
        {name}
      </th>
      <td className={`${CELL} text-right font-mono text-mono`}>{left.toFixed(3)}</td>
      <td className={`${CELL} text-right font-mono text-mono`}>{right.toFixed(3)}</td>
      <td className={`${CELL} whitespace-nowrap text-right`}>
        <Delta delta={delta} against={against} />
      </td>
    </tr>
  );
}

export function MetricsTable({
  comparison,
  metrics,
}: {
  readonly comparison: Comparison;
  readonly metrics: MetricsComparison;
}) {
  const against = againstOf(comparison);
  return (
    <Table label="지표" first="지표" comparison={comparison}>
      {METRIC_ROWS.map(({ key, label }) => (
        <Row
          key={key}
          name={label}
          left={metrics.left[key]}
          right={metrics.right[key]}
          delta={metrics.difference[key]}
          against={against}
        />
      ))}
    </Table>
  );
}

export function GroupTable({ comparison }: { readonly comparison: Comparison }) {
  const against = againstOf(comparison);
  const styles = (["sentence", "keyword"] as const).flatMap((style) => {
    const found = comparison.styles[style];
    return found === undefined ? [] : [{ name: STYLE_LABEL[style], metrics: found }];
  });
  const tags = Object.entries(comparison.tags)
    .toSorted(([a], [b]) => a.localeCompare(b, "ko"))
    .map(([name, metrics]) => ({ name, metrics }));
  return (
    <Table label="문체와 꼬리표마다 적중률@5" first="문체와 꼬리표" comparison={comparison}>
      {[...styles, ...tags].map(({ name, metrics }, index) => (
        <Row
          key={`${index < styles.length ? "style" : "tag"}/${name}`}
          name={name}
          left={metrics.left.hit_at_5}
          right={metrics.right.hit_at_5}
          delta={metrics.difference.hit_at_5}
          against={against}
        />
      ))}
    </Table>
  );
}

/** 다른 조건만 줄로 보이고, 같은 것은 문장에 이름만 적는다. */
export function ConditionsTable({ comparison }: { readonly comparison: Comparison }) {
  const { differences, left, right } = comparison;
  const same = sameSentence(comparison.same_conditions);
  const note =
    differences.length === 0
      ? "달라진 조건이 없습니다."
      : `${same === null ? "" : `${same} `}조건이 달라 숫자의 차이가 무엇 때문인지는 이것만으로 가를 수 없습니다.`;
  return (
    <>
      <p className="text-small text-text-muted">{note}</p>
      {differences.length === 0 ? null : (
        <ScrollRegion label="달라진 조건 표">
          <table aria-label="달라진 조건" className="w-full border-collapse text-table">
            <thead>
              <tr className="border-b border-border bg-bg">
                <th scope="col" className={`${HEAD} text-left`}>
                  조건
                </th>
                <th scope="col" className={`${HEAD} text-left`}>
                  {runColumn(left, right)}
                </th>
                <th scope="col" className={`${HEAD} text-left`}>
                  {runColumn(right, left)}
                </th>
              </tr>
            </thead>
            <tbody>
              {differences.map((difference) => (
                <tr
                  key={`${difference.condition}/${difference.field ?? ""}`}
                  className="border-b border-border last:border-b-0"
                >
                  <td className={`${CELL} whitespace-nowrap`}>{conditionLabel(difference)}</td>
                  <td className={CELL}>
                    <span className="block min-w-cell-min break-keep wrap-anywhere">
                      {conditionValue(difference, difference.left, left)}
                    </span>
                  </td>
                  <td className={CELL}>
                    <span className="block min-w-cell-min break-keep wrap-anywhere">
                      {conditionValue(difference, difference.right, right)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
    </>
  );
}
