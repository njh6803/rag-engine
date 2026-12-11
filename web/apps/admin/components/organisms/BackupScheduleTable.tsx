// 백업 예약 표(backup-upgrade 명세 "화면", 그려 둔 보드 bk, bk-m, 티켓 14). 열은 이름과 켜기(스위치), 일정, 보관 개수, 다음 실행,
// 마지막 백업, 동작이다. 쪽을 나누지 않고 서버가 준 이름 차례 그대로다. 일정은 화면이 만든 풀이(`매일 02:00`)에 흐린 cron
// 표현식을 덧붙이고, 풀이가 없는 표현식은 cron 만 고정폭으로 보인다. 다음 실행은 꺼진 예약이면 "꺼짐"이다. 마지막 백업은 시작한
// 시각과 결과 배지이고 기록이 없으면 칸이 빈다. 시각은 서버의 일정 시간대다.
//
// 375 화면은 표가 아니라 한 열의 목록 꼴로 선다(보드 bk-m). 줄마다 위에 스위치와 ⋯, 그 아래에 "일정, 보관 개수", "다음 실행 …",
// "마지막 백업 …"이 선다. 같은 요소를 CSS 로만 다시 늘어놓으므로 DOM 은 하나다(`BackupTable` 과 같은 방식이다). 표의 뜻이 CSS 에
// 흔들리지 않게 역할(role)을 적어 둔다.
//
// 이 부품은 서버 요청을 모른다. 켜고 끄기, 수정, 삭제는 줄이 `onToggle`, `onEdit`, `onDelete` 로 알린다.
import { Switch } from "@rag-engine/ui";
import type { ReactNode } from "react";
import type { BackupScheduleItem } from "../../api/backups";
import { backupScheduleWords } from "../../format/backupSchedule";
import { backupWhen } from "../../format/backups";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { type BadgeState, StateBadge } from "../molecules/StateBadge";
import { BackupMenu } from "./BackupMenu";

const BADGE = {
  complete: "succeeded",
  failed: "failed",
} as const satisfies Record<NonNullable<BackupScheduleItem["last_backup"]>["status"], BadgeState>;

const HEAD = "h-row whitespace-nowrap px-3 text-left text-small font-medium text-text-muted";
// 줄 하나: 좁은 폭에서는 줄이 바뀌는 가로 배치이고, 넓은 폭에서는 표의 줄이다. 칸의 순서는 `order` 로 바꾸므로 넓은 폭의 표에는
// 영향이 없다.
const ROW = "flex flex-wrap items-center gap-y-1 px-4 pt-3 pb-3 wide:table-row wide:p-0";
const CELL = "wide:table-cell wide:px-3";

interface BackupScheduleTableProps {
  readonly schedules: readonly BackupScheduleItem[];
  /** 서버의 일정 시간대 이름. 시각은 이 시간대로 쓴다. */
  readonly timezone: string;
  /** 켜고 끄는 요청이 가는 중인 예약의 이름들. 그 줄의 스위치는 잠깐 막힌다. */
  readonly switching: ReadonlySet<string>;
  readonly onToggle: (schedule: BackupScheduleItem, enabled: boolean) => void;
  readonly onEdit: (schedule: BackupScheduleItem) => void;
  readonly onDelete: (schedule: BackupScheduleItem) => void;
  /**
   * 이 이름의 줄 끝 메뉴를 연 채 그린다. 열린 모양을 사진에 남기려는 견본이 args 로 준다. 화면(pages)은 쓰지 않는다.
   */
  readonly openMenuOf?: string;
}

export function BackupScheduleTable({
  schedules,
  timezone,
  switching,
  onToggle,
  onEdit,
  onDelete,
  openMenuOf,
}: BackupScheduleTableProps) {
  return (
    <ScrollRegion label="백업 예약 표">
      <table
        role="table"
        aria-label="백업 예약 목록"
        className="block w-full border-collapse text-table wide:table"
      >
        <thead
          role="rowgroup"
          className="hidden border-b border-border bg-bg wide:table-header-group"
        >
          <tr role="row">
            <th role="columnheader" scope="col" className={HEAD}>
              이름과 켜기
            </th>
            <th role="columnheader" scope="col" className={HEAD}>
              일정
            </th>
            <th role="columnheader" scope="col" className={HEAD}>
              보관 개수
            </th>
            <th role="columnheader" scope="col" className={HEAD}>
              다음 실행
            </th>
            <th role="columnheader" scope="col" className={HEAD}>
              마지막 백업
            </th>
            <th role="columnheader" scope="col" className="h-row">
              <span className="sr-only">동작</span>
            </th>
          </tr>
        </thead>
        <tbody role="rowgroup" className="block wide:table-row-group">
          {schedules.map((schedule, index) => (
            <Row
              key={schedule.name}
              schedule={schedule}
              timezone={timezone}
              last={index === schedules.length - 1}
              above={index === schedules.length - 1 && schedules.length > 1}
              switching={switching.has(schedule.name)}
              menuOpen={schedule.name === openMenuOf}
              onToggle={onToggle}
              onEdit={onEdit}
              onDelete={onDelete}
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
  schedule,
  timezone,
  last,
  above,
  switching,
  menuOpen,
  onToggle,
  onEdit,
  onDelete,
}: {
  readonly schedule: BackupScheduleItem;
  readonly timezone: string;
  readonly last: boolean;
  /** 줄 끝 메뉴를 단추 위로 연다(표의 마지막 줄). */
  readonly above: boolean;
  readonly switching: boolean;
  readonly menuOpen: boolean;
  readonly onToggle: (schedule: BackupScheduleItem, enabled: boolean) => void;
  readonly onEdit: (schedule: BackupScheduleItem) => void;
  readonly onDelete: (schedule: BackupScheduleItem) => void;
}) {
  const words = backupScheduleWords(schedule.schedule);
  const nextRun = schedule.next_run_at === null ? "" : backupWhen(schedule.next_run_at, timezone);
  const lastBackup = schedule.last_backup;
  return (
    <tr role="row" className={`${ROW} ${last ? "" : "border-b border-border"}`}>
      <Cell className={`order-1 w-3/4 min-w-0 pr-2 ${CELL} wide:w-auto`}>
        <Switch
          label={schedule.name}
          checked={schedule.enabled}
          disabled={switching}
          onChange={(enabled) => {
            onToggle(schedule, enabled);
          }}
        />
      </Cell>
      <Cell className={`order-3 pr-1 ${CELL}`}>
        {words.raw ? (
          <span className="font-mono text-mono">{words.text}</span>
        ) : (
          <>
            <span>{words.text}</span>{" "}
            <span className="font-mono text-mono text-text-muted">{schedule.schedule}</span>
          </>
        )}
        <span aria-hidden="true" className="wide:hidden">
          ,
        </span>
      </Cell>
      <Cell className={`order-4 whitespace-nowrap ${CELL}`}>
        <span className="wide:hidden">보관 </span>
        <span className="font-mono text-mono">{`${String(schedule.retention)}개`}</span>
      </Cell>
      <Cell className={`order-5 w-full ${CELL} wide:w-auto`}>
        <span className="text-text-muted wide:hidden">다음 실행 </span>
        {schedule.enabled && nextRun !== "" ? (
          <span className="font-mono text-mono">{nextRun}</span>
        ) : (
          <span className="text-text-muted">꺼짐</span>
        )}
      </Cell>
      <Cell className={`order-6 w-full max-wide:empty:hidden ${CELL} wide:w-auto`}>
        {lastBackup === null ? null : (
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-text-muted wide:hidden">마지막 백업</span>
            <StateBadge state={BADGE[lastBackup.status]} />
            <span className="font-mono text-mono">
              {backupWhen(lastBackup.started_at, timezone)}
            </span>
          </span>
        )}
      </Cell>
      <Cell
        className={`order-2 flex w-1/4 justify-end ${CELL} wide:w-auto wide:pr-1 wide:pl-0 wide:text-right`}
      >
        <BackupMenu
          label={`${schedule.name} 예약의 동작`}
          above={above}
          initiallyOpen={menuOpen}
          onEdit={() => {
            onEdit(schedule);
          }}
          onDelete={() => {
            onDelete(schedule);
          }}
        />
      </Cell>
    </tr>
  );
}
