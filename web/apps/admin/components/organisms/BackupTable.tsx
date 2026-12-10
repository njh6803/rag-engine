// 백업 목록 표(backup-upgrade 명세 "화면", 그려 둔 보드 bk, bk-m). 열은 생성 시각, 생성 방법, 크기, 상태, 파일, 동작이다. 최근
// 것부터 서버가 준 차례 그대로다. 상태는 배지 셋이고(성공, 실패, 백업 중) 실패 기록은 그 줄 아래에 실패 까닭이 한 줄 서며, 만드는
// 중인 줄에는 동작 메뉴가 없다. 이름과 시작 시각이 비어 있는 대기 중의 줄은 파일 칸과 생성 시각 칸이 빈다(그 줄의 생성 시각은
// 명세에 없어 비우는 것을 기본으로 했다).
//
// 375 화면은 표가 아니라 한 열의 목록 꼴로 선다(보드 bk-m). 줄마다 위에 생성 시각과 ⋯, 가운데에 생성 방법과 크기와 배지, 아래에
// 파일 이름이 서고, 실패 까닭은 그 줄 아래에 선다. 같은 요소를 CSS 로만 다시 늘어놓으므로 DOM 은 하나다. 표의 뜻이 CSS 에
// 흔들리지 않게 역할(role)을 적어 둔다.
//
// 이 부품은 서버 요청을 모른다. 삭제는 줄의 메뉴가 `onDelete` 로 알린다.
import type { ReactNode } from "react";
import type { BackupRow } from "../../api/backups";
import { backupFailureText, backupSize, backupTrigger, backupWhen } from "../../format/backups";
import { type BadgeState, StateBadge } from "../molecules/StateBadge";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { BackupMenu } from "./BackupMenu";

const BADGE = {
  complete: "succeeded",
  failed: "failed",
  running: "backing_up",
} as const satisfies Record<BackupRow["status"], BadgeState>;

const HEAD = "h-row whitespace-nowrap px-3 text-left text-small font-medium text-text-muted";
// 줄 하나: 좁은 폭에서는 줄이 바뀌는 가로 배치(시각 4분의 3과 메뉴 4분의 1 / 방법·크기·배지 / 파일 한 줄)이고, 넓은 폭에서는
// 표의 줄이다. 칸의 순서는 `order` 로 바꾸므로 넓은 폭의 표에는 영향이 없다.
const ROW = "flex flex-wrap items-center gap-y-1 px-4 pt-3 wide:table-row wide:p-0";
const CELL = "wide:table-cell wide:px-3";

interface BackupTableProps {
  readonly rows: readonly BackupRow[];
  /** 서버의 일정 시간대 이름. 시각은 이 시간대로 쓴다. */
  readonly timezone: string;
  readonly onDelete: (row: BackupRow) => void;
  /**
   * 이 이름의 줄 끝 메뉴를 연 채 그린다. 열린 모양을 사진에 남기려는 견본이 args 로 준다. 화면(pages)은 쓰지 않는다.
   */
  readonly openMenuOf?: string;
}

export function BackupTable({ rows, timezone, onDelete, openMenuOf }: BackupTableProps) {
  return (
    <ScrollRegion label="백업 표">
      <table
        role="table"
        aria-label="백업 목록, 최근 것부터"
        className="block w-full border-collapse text-table wide:table"
      >
        <thead
          role="rowgroup"
          className="hidden border-b border-border bg-bg wide:table-header-group"
        >
          <tr role="row">
            <th role="columnheader" scope="col" className={HEAD}>
              생성 시각
            </th>
            <th role="columnheader" scope="col" className={HEAD}>
              생성 방법
            </th>
            <th role="columnheader" scope="col" className={HEAD}>
              크기
            </th>
            <th role="columnheader" scope="col" className={HEAD}>
              상태
            </th>
            <th role="columnheader" scope="col" className={HEAD}>
              파일
            </th>
            <th role="columnheader" scope="col" className="h-row">
              <span className="sr-only">동작</span>
            </th>
          </tr>
        </thead>
        <tbody role="rowgroup" className="block wide:table-row-group">
          {rows.map((row, index) => (
            <Row
              key={row.name ?? `waiting-${String(index)}`}
              row={row}
              timezone={timezone}
              last={index === rows.length - 1}
              above={index === rows.length - 1 && rows.length > 1}
              onDelete={onDelete}
              menuOpen={row.name !== null && row.name === openMenuOf}
            />
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}

function Cell({
  className,
  children,
}: {
  readonly className: string;
  readonly children?: ReactNode;
}) {
  return (
    <td role="cell" className={className}>
      {children}
    </td>
  );
}

function Row({
  row,
  timezone,
  last,
  above,
  onDelete,
  menuOpen,
}: {
  readonly row: BackupRow;
  readonly timezone: string;
  readonly last: boolean;
  /** 줄 끝 메뉴를 단추 위로 연다(표의 마지막 줄). */
  readonly above: boolean;
  readonly onDelete: (row: BackupRow) => void;
  readonly menuOpen: boolean;
}) {
  const when = backupWhen(row.started_at, timezone);
  const failure = row.failure;
  // 실패 까닭은 줄 아래의 줄이라 그 줄이 있으면 이 줄의 아래 선은 까닭 줄이 긋는다.
  const border = failure === null && !last ? "border-b border-border" : "";
  return (
    <>
      <tr role="row" className={`${ROW} ${failure === null ? "pb-3" : "pb-1"} ${border}`}>
        <Cell className={`order-1 w-3/4 max-wide:empty:hidden ${CELL} wide:h-row wide:w-auto`}>
          {when === "" ? null : (
            <span className="font-mono text-mono font-medium wide:font-regular">{when}</span>
          )}
        </Cell>
        <Cell className={`order-3 pr-2 text-small wide:text-table ${CELL} whitespace-nowrap`}>
          <Trigger row={row} />
          <span aria-hidden="true" className="wide:hidden">
            ,
          </span>
        </Cell>
        <Cell className={`order-4 pr-2 text-small ${CELL} whitespace-nowrap`}>
          {row.size_bytes === null ? (
            <span className="text-text-muted">-</span>
          ) : (
            <span className="font-mono text-mono">{backupSize(row.size_bytes)}</span>
          )}
        </Cell>
        <Cell className={`order-5 ${CELL}`}>
          <StateBadge state={BADGE[row.status]} />
        </Cell>
        <Cell className={`order-6 w-full max-wide:empty:hidden ${CELL} wide:w-auto`}>
          {row.name === null ? null : (
            <span className="font-mono text-mono text-text-muted wrap-anywhere wide:whitespace-nowrap">
              {row.name}
            </span>
          )}
        </Cell>
        <Cell
          className={`order-2 flex w-1/4 justify-end ${CELL} wide:w-auto wide:pr-1 wide:pl-0 wide:text-right`}
        >
          {row.status === "running" || row.name === null ? null : (
            <BackupMenu
              label={`${when === "" ? row.name : when} 백업의 동작`}
              above={above}
              initiallyOpen={menuOpen}
              onDelete={() => {
                onDelete(row);
              }}
            />
          )}
        </Cell>
      </tr>
      {failure === null ? null : (
        <tr
          role="row"
          className={`block px-4 pb-3 wide:table-row wide:px-0 ${last ? "" : "border-b border-border"}`}
        >
          <td
            role="cell"
            colSpan={6}
            className="block text-small text-text-muted wide:table-cell wide:px-3 wide:pb-2"
          >
            {backupFailureText(failure)}
          </td>
        </tr>
      )}
    </>
  );
}

function Trigger({ row }: { readonly row: BackupRow }) {
  if (row.trigger === "schedule" && row.schedule_name !== null) {
    return (
      <>
        <span className="font-mono text-mono">{row.schedule_name}</span> 예약
      </>
    );
  }
  return <>{backupTrigger(row)}</>;
}
