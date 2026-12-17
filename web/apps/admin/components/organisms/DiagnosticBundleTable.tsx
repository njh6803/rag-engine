// 진단 묶음 목록 표(diag-bundle 명세 "화면", 그려 둔 보드 sys-b, sys-m). 열은 생성 시각, 생성 방법, 크기, 파일, 동작이다. 최근 것부터
// 서버가 준 차례 그대로다. 줄 끝에 "내려받기" 링크와 ⋯ 메뉴("삭제")가 선다.
//
// 375 화면은 표가 아니라 가로줄로 나눈 목록 꼴로 선다(보드 sys-m). 줄마다 위에 생성 시각과 "내려받기"와 ⋯, 가운데에 생성 방법과
// 크기, 아래에 파일 이름이 선다. 같은 요소를 CSS 로만 다시 늘어놓으므로 DOM 은 하나다. 표의 뜻이 CSS 에 흔들리지 않게
// 역할(role)을 적어 둔다. 백업 표(`BackupTable`)와 같은 방법이다.
//
// 이 부품은 서버 요청을 모른다. 삭제는 줄의 메뉴가 `onDelete` 로 알린다.
import type { ReactNode } from "react";
import { type DiagnosticBundle, diagnosticBundlePath } from "../../api/diagnostics";
import { bundleRow } from "../../format/diagnostics";
import { DownloadLink } from "../molecules/DownloadLink";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { BackupMenu } from "./BackupMenu";

const HEAD = "h-row whitespace-nowrap px-3 text-left text-small font-medium text-text-muted";
// 줄 하나: 좁은 폭에서는 줄이 바뀌는 가로 배치(시각 / 내려받기와 메뉴 / 방법과 크기 / 파일 한 줄)이고, 넓은 폭에서는 표의 줄이다.
// 칸의 순서는 `order` 로 바꾸므로 넓은 폭의 표에는 영향이 없다.
const ROW = "flex flex-wrap items-center gap-y-1 px-4 py-3 wide:table-row wide:p-0";
const CELL = "wide:table-cell wide:px-3";

interface DiagnosticBundleTableProps {
  readonly items: readonly DiagnosticBundle[];
  /** 서버의 일정 시간대 이름. 시각은 이 시간대로 쓴다. */
  readonly timezone: string;
  readonly onDelete: (bundle: DiagnosticBundle) => void;
  /**
   * 이 이름의 줄 끝 메뉴를 연 채 그린다. 열린 모양을 사진에 남기려는 견본이 args 로 준다. 화면(pages)은 쓰지 않는다.
   */
  readonly openMenuOf?: string;
}

export function DiagnosticBundleTable({
  items,
  timezone,
  onDelete,
  openMenuOf,
}: DiagnosticBundleTableProps) {
  return (
    <ScrollRegion label="진단 묶음 표">
      <table
        role="table"
        aria-label="진단 묶음, 최근 것부터"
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
              파일
            </th>
            <th role="columnheader" scope="col" className="h-row">
              <span className="sr-only">동작</span>
            </th>
          </tr>
        </thead>
        <tbody role="rowgroup" className="block wide:table-row-group">
          {items.map((bundle, index) => (
            <Row
              key={bundle.name}
              bundle={bundle}
              timezone={timezone}
              last={index === items.length - 1}
              above={index === items.length - 1 && items.length > 1}
              onDelete={onDelete}
              menuOpen={bundle.name === openMenuOf}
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
  bundle,
  timezone,
  last,
  above,
  onDelete,
  menuOpen,
}: {
  readonly bundle: DiagnosticBundle;
  readonly timezone: string;
  readonly last: boolean;
  /** 줄 끝 메뉴를 단추 위로 연다(표의 마지막 줄). */
  readonly above: boolean;
  readonly onDelete: (bundle: DiagnosticBundle) => void;
  readonly menuOpen: boolean;
}) {
  const row = bundleRow(bundle, timezone);
  return (
    <tr role="row" className={`${ROW} ${last ? "" : "border-b border-border"}`}>
      <Cell className={`order-1 w-1/2 ${CELL} wide:h-row wide:w-auto whitespace-nowrap`}>
        <span className="font-mono text-mono font-medium wide:font-regular">{row.when}</span>
      </Cell>
      <Cell className={`order-3 pr-2 text-small wide:text-table ${CELL} whitespace-nowrap`}>
        {row.via}
        <span aria-hidden="true" className="wide:hidden">
          ,
        </span>
      </Cell>
      <Cell className={`order-4 text-small ${CELL} whitespace-nowrap`}>
        <span className="font-mono text-mono">{row.size}</span>
      </Cell>
      <Cell className={`order-5 w-full ${CELL} wide:w-auto`}>
        <span className="font-mono text-mono text-text-muted wrap-anywhere wide:whitespace-nowrap">
          {row.name}
        </span>
      </Cell>
      <Cell className={`order-2 w-1/2 ${CELL} wide:w-auto wide:pr-1 wide:pl-0`}>
        <div className="flex items-center justify-end gap-1">
          <DownloadLink
            href={diagnosticBundlePath(row.name)}
            fileName={row.name}
            label={`${row.when} 진단 묶음 내려받기`}
          >
            내려받기
          </DownloadLink>
          <BackupMenu
            label={`${row.when} 진단 묶음의 동작`}
            above={above}
            initiallyOpen={menuOpen}
            onDelete={() => {
              onDelete(bundle);
            }}
          />
        </div>
      </Cell>
    </tr>
  );
}
