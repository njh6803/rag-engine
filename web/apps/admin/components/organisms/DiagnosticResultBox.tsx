// "가장 최근 묶음의 점검 결과" 상자(diag-bundle 명세 "화면", 그려 둔 보드 sys-b, Main, sys-m). 상자 머리는 제목과 표지(문제 N, 확인
// 못 함 N)와 "<생성 시각> 생성"이고, 그 아래에 문제인 점검과 확인 못 함인 점검이 한 줄씩 원인 문장과 함께 선다. 줄 아래의 글은
// 정상인 점검과 쓰지 않는 점검이다. 모두 정상이면 머리와 줄 없이 한 문장만 선다(보드 Main). 가장 최근 묶음의 점검 결과를 읽지
// 못했으면(`checks` 가 null) 안내 한 줄이다.
//
// 글자는 `format/diagnostics` 가 짓고 이 부품은 그린다. 서버 요청을 모른다.
import { Icon } from "@rag-engine/ui";
import type { LatestDiagnosticBundle } from "../../api/diagnostics";
import { backupWhen } from "../../format/backups";
import {
  allOkParts,
  type CheckLine,
  latestResult,
  type ResultBadge,
  splitBackticks,
} from "../../format/diagnostics";
import { StateBadge } from "../molecules/StateBadge";

interface DiagnosticResultBoxProps {
  readonly latest: LatestDiagnosticBundle;
  /** 서버의 일정 시간대 이름. 생성 시각은 이 시간대로 쓴다. */
  readonly timezone: string;
}

const BOX = "rounded-l border border-border bg-bg-raised px-4 py-3";

export function DiagnosticResultBox({ latest, timezone }: DiagnosticResultBoxProps) {
  const when = backupWhen(latest.created_at, timezone);
  if (latest.checks === null) {
    return (
      <div className={`${BOX} flex flex-col gap-3`}>
        <Head when={when} />
        <p className="text-body">
          가장 최근 묶음의 점검 결과를 읽지 못했습니다. 파일을 내려받아 직접 여세요.
        </p>
      </div>
    );
  }
  const result = latestResult(latest.checks);
  if (result.badge.state === "ok") {
    const [before, after] = allOkParts(result.unused);
    return (
      <div className={`${BOX} flex items-center gap-2`}>
        <span className="inline-flex text-success">
          <Icon name="circle-check" size="16" />
        </span>
        <span className="text-body">
          {before}
          <span className="font-mono text-mono">{when}</span>
          {after}
        </span>
      </div>
    );
  }
  return (
    <div className={BOX}>
      <Head when={when} badge={result.badge} />
      <ul aria-label="문제가 있는 점검" className="m-0 list-none p-0">
        {result.lines.map((line) => (
          <Line key={line.key} line={line} />
        ))}
      </ul>
      {result.foot === null ? null : (
        <p className="border-t border-border pt-3 text-small text-text-muted">{result.foot}</p>
      )}
    </div>
  );
}

function Head({ when, badge }: { readonly when: string; readonly badge?: ResultBadge }) {
  return (
    <div className={`flex flex-wrap items-center gap-2 ${badge === undefined ? "" : "pb-3"}`}>
      <span className="text-body font-semibold">가장 최근 묶음의 점검 결과</span>
      {badge === undefined ? null : <StateBadge state={badge.state} label={badge.label} />}
      <span className="text-small text-text-muted">
        <span className="font-mono text-mono">{when}</span> 생성
      </span>
    </div>
  );
}

function Line({ line }: { readonly line: CheckLine }) {
  const problem = line.kind === "problem";
  return (
    <li className="flex gap-3 border-t border-border py-3">
      <span className={`inline-flex pt-1 ${problem ? "text-danger" : "text-text-muted"}`}>
        <Icon name={problem ? "circle-x" : "circle-minus"} size="16" />
      </span>
      <div className="flex min-w-0 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-body font-semibold">{line.title}</span>
          {line.code === null ? null : (
            <span className="font-mono text-mono text-text-muted">{line.code}</span>
          )}
          {problem ? null : <span className="text-small text-text-muted">확인 못 함</span>}
        </div>
        <p className="text-body wrap-anywhere">
          {splitBackticks(line.cause).map((segment, index) =>
            segment.code ? (
              <code key={index} className="font-mono text-mono">
                {segment.text}
              </code>
            ) : (
              segment.text
            ),
          )}
        </p>
      </div>
    </li>
  );
}
