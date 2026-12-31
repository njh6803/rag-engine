// 평가 세트 하나의 화면 위쪽(eval-screen 명세 "화면"의 "평가 세트", 그려 둔 보드 set). 경로, 이름과 설명과 수정한 때, CSV
// 단추와 "평가 시작"(그 세트를 골라 둔 시작 창), ⋯ 메뉴,
// "확인 필요" 알림, "문서가 든 지식베이스" 표다. 표의 "최근 평가"는 짝의 화면으로 간다. 서버 요청은 모르고 처리기로 받는다.

import { Alert, Button } from "@rag-engine/ui";
import Link from "next/link";
import { exportPath, type EvaluationSetDetail } from "../../api/evaluations";
import type { EvaluationPair } from "../../api/evaluations/runs";
import { pairHref } from "../../format/evaluationPairs";
import { exportFileName } from "../../format/evaluationCsv";
import { needsCheckSentence } from "../../format/evaluations";
import { count, monthDayTime } from "../../format/time";
import { DownloadLink } from "../molecules/DownloadLink";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { EvaluationMenu } from "./EvaluationMenu";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2";
const CRUMB = "text-accent hover:text-text";

interface EvaluationSetOverviewProps {
  readonly set: EvaluationSetDetail;
  /** 짝의 목록. 읽기 전에는 null 이다. */
  readonly pairs: readonly EvaluationPair[] | null;
  /** 메뉴를 처음부터 연 채 그린다. 사진 비교의 견본이 쓴다. */
  readonly menuOpen?: boolean;
  /** 이 세트를 골라 둔 평가 시작 창을 연다. */
  readonly onStart: () => void;
  readonly onUploadAgain: () => void;
  readonly onRename: () => void;
  readonly onDelete: () => void;
  /** 알림의 "N건만 보기". */
  readonly onShowNeedsCheck: () => void;
}

/** 지식베이스 한 줄의 "최근 평가". 끝난 평가의 때나 없다는 글이고, 짝이 있으면 짝의 화면으로 간다. */
function Recent({
  setId,
  knowledgeBaseId,
  pairs,
}: {
  readonly setId: string;
  readonly knowledgeBaseId: string;
  readonly pairs: readonly EvaluationPair[] | null;
}) {
  if (pairs === null) {
    return null;
  }
  const pair = pairs.find(
    (line) => line.evaluation_set_id === setId && line.knowledge_base_id === knowledgeBaseId,
  );
  if (pair === undefined) {
    return <span className="text-text-muted">돌린 적 없음</span>;
  }
  const latest = pair.latest_run;
  const at = latest === null ? null : (latest.started_at ?? latest.finished_at);
  return (
    <Link
      href={pairHref(setId, knowledgeBaseId)}
      className={at === null ? CRUMB : `font-mono text-mono ${CRUMB}`}
    >
      {at === null ? "끝난 평가 없음" : monthDayTime(at)}
    </Link>
  );
}

function Coverage({ set, pairs }: Pick<EvaluationSetOverviewProps, "set" | "pairs">) {
  if (set.knowledge_bases.length === 0 || set.document_count === 0) {
    return null;
  }
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 className="text-body font-semibold">문서가 든 지식베이스</h2>
        <p className="text-body text-text-muted">
          {`이 세트의 기대 근거가 가리키는 문서 ${count(set.document_count)}건이 어디에 들어 있는지 보입니다.`}
        </p>
      </div>
      <ScrollRegion label="세트의 문서가 든 지식베이스 표">
        <table
          aria-label="세트의 문서가 든 지식베이스"
          className="w-full border-collapse text-table"
        >
          <thead>
            <tr className="border-b border-border bg-bg">
              <th scope="col" className={`${HEAD} text-left`}>
                지식베이스
              </th>
              <th scope="col" className={`${HEAD} text-left`}>
                세트의 문서
              </th>
              <th scope="col" className={`${HEAD} text-left`}>
                최근 평가
              </th>
            </tr>
          </thead>
          <tbody>
            {set.knowledge_bases.map((line) => (
              <tr key={line.id} className="border-b border-border last:border-b-0">
                <td className={`${CELL} wrap-anywhere`}>{line.name}</td>
                <td className={`${CELL} whitespace-nowrap`}>
                  <span className="font-mono text-mono">{count(set.document_count)}</span>건 중{" "}
                  <span className="font-mono text-mono">{count(line.document_count)}</span>건
                </td>
                <td className={`${CELL} whitespace-nowrap`}>
                  <Recent setId={set.id} knowledgeBaseId={line.id} pairs={pairs} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollRegion>
    </section>
  );
}

export function EvaluationSetOverview({
  set,
  pairs,
  menuOpen = false,
  onStart,
  onUploadAgain,
  onRename,
  onDelete,
  onShowNeedsCheck,
}: EvaluationSetOverviewProps) {
  const waiting = set.needs_check.query_count;
  const modified = `${monthDayTime(set.modified_at)}에 수정했습니다.`;
  return (
    <>
      <nav aria-label="경로" className="flex flex-wrap items-center gap-2 text-small">
        <Link href="/evaluations" className={CRUMB}>
          검색 평가
        </Link>
        <span aria-hidden="true" className="text-text-muted">
          /
        </span>
        <Link href="/evaluations?tab=sets" className={CRUMB}>
          평가 세트
        </Link>
        <span aria-hidden="true" className="text-text-muted">
          /
        </span>
        <span aria-current="page" className="text-text-muted wrap-anywhere">
          {set.name}
        </span>
      </nav>
      <ScreenHeader
        title={set.name}
        description={set.description === "" ? modified : `${set.description} ${modified}`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <DownloadLink href={exportPath(set.id)} fileName={exportFileName(set.name)}>
              CSV로 내려받기
            </DownloadLink>
            <Button variant="secondary" onClick={onUploadAgain}>
              CSV 다시 올리기
            </Button>
            <Button variant="primary" onClick={onStart}>
              평가 시작
            </Button>
            <EvaluationMenu
              label="평가 세트 동작"
              initiallyOpen={menuOpen}
              items={[
                { label: "이름과 설명 수정", onSelect: onRename },
                { label: "평가 세트 삭제", danger: true, onSelect: onDelete },
              ]}
            />
          </div>
        }
      />
      {waiting === 0 ? null : (
        <Alert
          tone="warning"
          title={`기대 근거를 확인해야 하는 질의가 ${count(waiting)}건 있습니다`}
          actions={
            <Button variant="secondary" onClick={onShowNeedsCheck}>
              {`${count(waiting)}건만 보기`}
            </Button>
          }
        >
          {needsCheckSentence(set.needs_check)}
        </Alert>
      )}
      <Coverage set={set} pairs={pairs} />
    </>
  );
}
