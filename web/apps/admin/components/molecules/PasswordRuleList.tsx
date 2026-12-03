// 비밀번호 규칙 목록(admin 명세 "운영자 계정과 비밀번호", 그려 둔 부품 cmp-pw-rules). 처음부터 보이고 규칙 넷마다 맞았는지를
// 아이콘 모양과 글자로 함께 적는다(색만으로 가르지 않는다). 맞으면 초록 `check` 와 "맞음", 아직 보내 보지 않아 맞지 않으면
// 흐린 `circle` 만 두고 글자는 달지 않으며(아직 틀린 것이 아니다), 보내 본 뒤에도 맞지 않으면 위험 색 `circle-x` 와 "못 맞춤"이다.
import { Icon } from "@rag-engine/ui";
import type { PasswordCheck } from "./passwordRules";

const RULES = [
  { key: "length", text: "8자 이상" },
  { key: "upper", text: "영문 대문자 1자 이상" },
  { key: "digit", text: "숫자 1자 이상" },
  { key: "special", text: "특수문자 1자 이상" },
] as const satisfies readonly { key: "length" | "upper" | "digit" | "special"; text: string }[];

interface PasswordRuleListProps {
  readonly check: PasswordCheck;
  /** 보내 본 적이 있다. 참이면 맞지 않는 규칙이 위험 색으로 보인다. */
  readonly submitted: boolean;
}

export function PasswordRuleList({ check, submitted }: PasswordRuleListProps) {
  return (
    <ul aria-label="비밀번호 규칙" className="m-0 flex list-none flex-col gap-1 p-0">
      {RULES.map(({ key, text }) => {
        if (check[key]) {
          return (
            <li key={key} className="flex items-center gap-2 text-small">
              <span className="flex items-center text-success">
                <Icon name="check" size="16" />
              </span>
              <span>{text}</span>
              <span className="text-text-muted">맞음</span>
            </li>
          );
        }
        if (submitted) {
          return (
            <li key={key} className="flex items-center gap-2 text-small">
              <span className="flex items-center text-danger">
                <Icon name="circle-x" size="16" />
              </span>
              <span>{text}</span>
              <span className="text-danger">못 맞춤</span>
            </li>
          );
        }
        return (
          <li key={key} className="flex items-center gap-2 text-small">
            <span className="flex items-center text-text-muted">
              <Icon name="circle" size="16" />
            </span>
            <span className="text-text-muted">{text}</span>
          </li>
        );
      })}
    </ul>
  );
}
