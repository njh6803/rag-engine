// 토큰 화면의 본문(admin 명세 "토큰", 그려 둔 보드 fx-tokens). 토큰 표와 그 아래 역할 설명 한 줄이 선다. 아직 읽은 값이 없으면
// (`tokens` 가 null) 읽는 중이거나(`reading`) 읽지 못한 채다. 읽지 못한 알림은 화면 문(AdminScreen)과 화면(pages)이 그리므로
// 이 부품은 읽는 중 표시만 그린다. 회수한 토큰은 쓰는 쪽이 미리 빼서 넘긴다.
import { Progress } from "@rag-engine/ui";
import type { Token } from "../../api/tokens";
import { pointsOnlyAtDeleted } from "../../format/tokens";
import { TokenTable } from "./TokenTable";

interface TokensViewProps {
  /** 보일 토큰들. 아직 읽지 못했으면 null 이다. */
  readonly tokens: readonly Token[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  /** 만료됨을 가르는 지금 시각. */
  readonly now: Date;
  /** 메뉴를 처음부터 연 채 그릴 토큰의 이름. 사진 비교의 견본이 쓴다. */
  readonly openMenuOf?: string | undefined;
  readonly onRevoke: (token: Token) => void;
}

export function TokensView({ tokens, reading, now, openMenuOf, onRevoke }: TokensViewProps) {
  if (tokens === null) {
    return reading ? <Progress value={null} label="토큰을 읽는 중" /> : null;
  }
  if (tokens.length === 0) {
    return <p className="text-body text-text-muted">발급한 토큰이 없습니다.</p>;
  }
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <TokenTable tokens={tokens} now={now} openMenuOf={openMenuOf} onRevoke={onRevoke} />
      {tokens.some(pointsOnlyAtDeleted) ? (
        <p className="text-small text-text-muted">
          삭제된 지식베이스만 가리키는 토큰은 아무것도 찾지 못합니다. 회수하고 새로 발급하세요.
        </p>
      ) : null}
      <p className="text-small text-text-muted">
        reader는 MCP의 검색 도구만, admin은 관리 API와 수집 API와 MCP를 모두 부릅니다. 회수한 토큰은
        목록에서 빠집니다.
      </p>
    </div>
  );
}
