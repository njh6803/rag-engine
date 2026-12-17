// "명령으로 생성" 절(diag-bundle 명세 "화면", 그려 둔 보드 sys-cmd, sys-m). 데이터베이스가 꺼져 로그인할 수 없거나 관리자 페이지가
// 뜨지 않을 때 서버에서 명령으로 진단 묶음을 생성하는 법이다. 접혀 있다가 "명령으로 생성하는 법 보기"로 펴면 네 단계가 나오고,
// 단계마다 글과 명령과 "명령 복사"가 있다. 넷째 단계 아래에는 로그를 보내기 전에 훑어보라는 주의가 선다. 명령의 글자는
// `format/diagnostics` 의 `DIAGNOSTIC_COMMANDS` 한 곳에서 오고, 이 부품은 그것을 그릴 뿐이다.
//
// 펴짐은 부모가 쥔다(controlled). 시간 초과 알림의 링크가 이 절을 펴고 그 자리로 내려가야 해서다. 제목의 `headingId` 도 부모가
// 정해 준다(링크가 그 자리를 찾는다).
import { COMMAND_STEPS, LOG_WARNING } from "../../format/diagnostics";
import { CopyCommand } from "../molecules/CopyCommand";

interface DiagnosticCommandSectionProps {
  /** 제목의 id. 시간 초과 알림의 링크가 이 자리로 내려간다. */
  readonly headingId: string;
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
}

export function DiagnosticCommandSection({
  headingId,
  open,
  onOpenChange,
}: DiagnosticCommandSectionProps) {
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <h2 id={headingId} className="text-body font-semibold">
        명령으로 생성
      </h2>
      <p className="max-w-form-max text-body text-text-muted">
        데이터베이스가 꺼져 로그인할 수 없거나 관리자 페이지가 뜨지 않으면, 서버에서 명령으로 진단
        묶음을 생성합니다. 명령으로 생성한 묶음도 이 목록에 보입니다.
      </p>
      <details
        open={open}
        onToggle={(event) => {
          onOpenChange(event.currentTarget.open);
        }}
        className="rounded-l border border-border bg-bg-raised"
      >
        <summary className="cursor-pointer px-4 py-3 text-body font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring">
          명령으로 생성하는 법 보기
        </summary>
        <div className="flex flex-col gap-4 px-4 pb-4">
          <ol className="m-0 flex list-decimal flex-col gap-3 pl-6 text-body">
            {COMMAND_STEPS.map((step) => (
              <li key={step.text}>
                <div className="flex flex-col gap-2">
                  <span>{step.text}</span>
                  {step.commands.map((command) => (
                    <CopyCommand key={command} command={command} />
                  ))}
                </div>
              </li>
            ))}
          </ol>
          <p className="text-small text-text-muted">{LOG_WARNING}</p>
        </div>
      </details>
    </section>
  );
}
