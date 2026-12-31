// 복원 칸(backup-upgrade 명세 "화면", 그려 둔 보드 bk-restore, bk-m). 복원은 이 화면에서 하지 않고 서버에서 명령으로 한다. 접혀
// 있다가 "복원하는 법 보기"로 펴면 꺼내기, 멈추기, 복원, 띄우기의 차례와 명령이 나오고, 차례마다 "명령 복사"가 있다. 그 아래에
// "복원한 뒤 할 일" 다섯과 "백업 파일은 비밀 파일입니다" 알림(서명 키를 바꾸는 명령과 출처를 아는 백업만 복원하라는 한 줄이 든다)이
// 선다. 다른 서버에 넣어 복원하는 차례는 화면에 두지 않는다(설치 안내가 적는다). 백업을 내려받거나 올리는 길도 없다.
// "복원한 뒤 할 일" 다섯째의 뒤 두 문장(백업한 뒤에 발급한 토큰은 사라진다)은 그려 둔 보드에 없다(api-port-and-reader-token
// 명세 "백업을 복원한 뒤"). 화면에는 토큰을 다시 만드는 명령을 적지 않는다.
//
// 명령의 `<파일 이름>` 자리에는 목록의 가장 최근 다 된 백업의 이름이 들어가고, 백업이 없으면 `<파일 이름>` 그대로 보인다. 이름을
// 고르는 일은 화면(`format/backups`)이 하고 이 부품은 받은 이름으로 명령을 지을 뿐이다.
import { Alert } from "@rag-engine/ui";
import { useId } from "react";
import { restoreCommands } from "../../format/backups";
import { CopyCommand } from "../molecules/CopyCommand";

interface RestoreGuideProps {
  /** 명령에 넣을 백업 파일의 이름. 다 된 백업이 없으면 null 이다(`<파일 이름>` 이 그대로 보인다). */
  readonly fileName: string | null;
  /**
   * 처음부터 편 채 그린다. 펴진 모양을 사진에 남기려는 견본이 args 로 준다. 화면(pages)은 쓰지 않는다.
   */
  readonly initiallyOpen?: boolean;
}

const AFTER_RESTORE = [
  "일정이 있는 가져오는 원천은 일시 중지됩니다. 원천 폴더가 붙었는지 본 뒤 원천마다 '지금 동기화'를 한 번 돌리고 '다시 시작'을 누르세요.",
  "백업 예약은 모두 꺼집니다. 이 화면에서 예약과 보관 개수를 본 뒤 켜세요.",
  "평가 일정은 모두 꺼집니다. 검색 평가에서 평가 세트와 지식베이스의 화면마다 일정을 본 뒤 켜세요.",
  "밀어 넣는 원천에서 백업한 뒤에 삭제한 문서가 되살아납니다. 다시 삭제하세요.",
  "백업한 뒤에 막은 계정과 회수한 인증 토큰이 되살아납니다. 다시 막거나 회수하세요. 백업한 뒤에 발급한 인증 토큰은 사라집니다. 다시 발급해 그 토큰을 쓰던 프로그램에 적으세요.",
] as const;

export function RestoreGuide({ fileName, initiallyOpen = false }: RestoreGuideProps) {
  const headingId = useId();
  const commands = restoreCommands(fileName);
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <h2 id={headingId} className="text-body font-semibold">
        복원
      </h2>
      <p className="max-w-form-max text-body text-text-muted">
        복원은 이 화면에서 하지 않고 서버에서 명령으로 합니다. 서버와 작업자를 멈춘 뒤 백업 파일
        하나로 데이터베이스와 원본을 백업한 때의 모습으로 되돌립니다.
      </p>
      <details
        open={initiallyOpen ? true : undefined}
        className="rounded-l border border-border bg-bg-raised"
      >
        <summary className="cursor-pointer px-4 py-3 text-body font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring">
          복원하는 법 보기
        </summary>
        <div className="flex flex-col gap-4 px-4 pb-4">
          <ol className="m-0 flex list-decimal flex-col gap-3 pl-6 text-body">
            <li>
              <div className="flex flex-col gap-2">
                <span>백업 파일을 서버 밖에도 두려면 꺼냅니다.</span>
                <CopyCommand command={commands.eject} />
              </div>
            </li>
            <li>
              <div className="flex flex-col gap-2">
                <span>서버, 작업자, 관리자 페이지를 멈춥니다.</span>
                <CopyCommand command={commands.stop} />
              </div>
            </li>
            <li>
              <div className="flex flex-col gap-2">
                <span>백업 파일로 복원합니다. 무엇을 덮어쓰는지 보이고 확인을 받습니다.</span>
                <CopyCommand command={commands.restore} />
              </div>
            </li>
            <li>
              <div className="flex flex-col gap-2">
                <span>다시 띄웁니다.</span>
                <CopyCommand command={commands.start} />
              </div>
            </li>
          </ol>
          <div className="flex flex-col gap-2">
            <h3 className="text-body font-semibold">복원한 뒤 할 일</h3>
            <ul className="m-0 flex list-disc flex-col gap-1 pl-6 text-body">
              {AFTER_RESTORE.map((text) => (
                <li key={text}>{text}</li>
              ))}
            </ul>
          </div>
          <Alert tone="warning" title="백업 파일은 비밀 파일입니다">
            <div className="flex flex-col gap-2">
              <p>
                서명 키, 비밀번호 해시, 로그인 기록, 문서 본문이 그대로 듭니다. 다른 기계에 둘 때도
                남이 읽지 못하게 두세요. 파일이 새었다고 보면 서명 키를 바꾸세요.
              </p>
              <p>
                출처를 아는 백업만 복원하세요. 복원은 백업 파일에 든 내용을 데이터베이스에서
                실행합니다.
              </p>
              <CopyCommand command={commands.rotate} />
            </div>
          </Alert>
        </div>
      </details>
    </section>
  );
}
