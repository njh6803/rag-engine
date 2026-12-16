// 토큰 목록의 표(admin 명세 "토큰", 그려 둔 보드 fx-tokens). 열은 이름, 역할, 지식베이스, 만료, 만든 시각이고 끝 칸의 ⋯ 메뉴가
// 회수를 연다. 토큰 하나가 한 줄이다. 만료된 토큰은 만료 시각 옆에 "만료됨" 표지가 붙는다(회수한 토큰은 쓰는 쪽이 미리 뺀다).
//
// 이 부품은 서버 요청을 모른다. 회수는 처리기로 받고, 만료됨을 가르는 지금 시각도 props 로 받는다.
import { Icon } from "@rag-engine/ui";
import type { Token } from "../../api/tokens";
import { isExpired, scopeOf, scopeText, shortId } from "../../format/tokens";
import { fullTime } from "../../format/time";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { StateBadge } from "../molecules/StateBadge";
import { TokenMenu } from "./TokenMenu";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted text-left";
const CELL = "px-3";

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

/**
 * 지식베이스 칸. 범위가 비면 "전부"다. 이름 있는 지식베이스는 쉼표로 잇고, 삭제된 지식베이스는 흐린 글과 `circle-off` 표지로
 * 따로 선다(그려 둔 보드 tok-list). 삭제된 것이 하나뿐이고 이름 있는 것이 없으면 UUID 앞부분을 함께 보여 어느 것이었는지
 * 알아보게 한다.
 */
function ScopeCell({ token }: { readonly token: Token }) {
  const { names, deleted } = scopeOf(token);
  const [only] = deleted;
  if (deleted.length === 0) {
    return <>{scopeText(token)}</>;
  }
  const mark = <Icon name="circle-off" size="16" />;
  if (names.length === 0 && deleted.length === 1 && only !== undefined) {
    return (
      <span className="flex flex-wrap items-center gap-2 text-text-muted">
        {mark}
        <span>삭제된 지식베이스</span>
        <Mono>{shortId(only)}</Mono>
      </span>
    );
  }
  return (
    <span className="flex flex-wrap items-center gap-2">
      {names.length === 0 ? null : <span>{`${names.join(", ")},`}</span>}
      <span className="flex items-center gap-1 text-text-muted">
        {mark}
        {`삭제된 지식베이스 ${String(deleted.length)}개`}
      </span>
    </span>
  );
}

interface TokenRowProps {
  readonly token: Token;
  readonly now: Date;
  /** 표의 마지막 줄이다. 메뉴를 위로 연다. */
  readonly last: boolean;
  /** 이 줄의 메뉴를 처음부터 연 채 그린다. */
  readonly menuOpen: boolean;
  readonly onRevoke: (token: Token) => void;
}

function TokenRow({ token, now, last, menuOpen, onRevoke }: TokenRowProps) {
  return (
    <tr className="border-b border-border last:border-b-0">
      <td className={`h-row ${CELL}`}>
        <span className="font-mono text-mono wrap-anywhere">{token.name}</span>
      </td>
      <td className={CELL}>
        <Mono>{token.role}</Mono>
      </td>
      <td className={CELL}>
        <ScopeCell token={token} />
      </td>
      <td className={CELL}>
        {token.expires_at === null ? (
          <span className="text-text-muted">없음</span>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <Mono>{fullTime(token.expires_at)}</Mono>
            {isExpired(token, now) ? <StateBadge state="expired" /> : null}
          </div>
        )}
      </td>
      <td className={CELL}>
        <span className="font-mono text-mono text-text-muted">{fullTime(token.created_at)}</span>
      </td>
      <td className="px-1 text-right">
        <TokenMenu
          name={token.name}
          above={last}
          initiallyOpen={menuOpen}
          onRevoke={() => {
            onRevoke(token);
          }}
        />
      </td>
    </tr>
  );
}

interface TokenTableProps {
  readonly tokens: readonly Token[];
  readonly now: Date;
  /** 메뉴를 처음부터 연 채 그릴 토큰의 이름. 사진 비교의 견본이 쓴다. */
  readonly openMenuOf?: string | undefined;
  readonly onRevoke: (token: Token) => void;
}

export function TokenTable({ tokens, now, openMenuOf, onRevoke }: TokenTableProps) {
  return (
    <ScrollRegion label="토큰 표">
      <table aria-label="토큰" className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <th scope="col" className={HEAD}>
              이름
            </th>
            <th scope="col" className={HEAD}>
              역할
            </th>
            <th scope="col" className={HEAD}>
              지식베이스
            </th>
            <th scope="col" className={HEAD}>
              만료
            </th>
            <th scope="col" className={HEAD}>
              만든 시각
            </th>
            <th scope="col" className="relative px-1">
              <span className="sr-only">동작</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {tokens.map((token, index) => (
            <TokenRow
              key={token.id}
              token={token}
              now={now}
              last={index === tokens.length - 1}
              menuOpen={token.name === openMenuOf}
              onRevoke={onRevoke}
            />
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}
