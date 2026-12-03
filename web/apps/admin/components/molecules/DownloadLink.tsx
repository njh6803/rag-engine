// 내려받기 링크(admin 명세 "화면", 티켓 18). 모양은 단추(`LinkButton`)와 같고, 화면을 옮기지 않고 파일을 받으므로 앱 안의 이동
// 링크(`next/link`)가 아니라 평범한 `<a download>` 다. 서버가 `attachment` 로 내므로 브라우저는 열지 않고 저장한다.
import { linkButtonClass } from "./LinkButton";

interface DownloadLinkProps {
  readonly href: string;
  /** 서버가 이름을 보내지 못했을 때 쓸 이름. 서버의 `Content-Disposition` 이 우선한다. */
  readonly fileName: string;
  readonly children: string;
}

export function DownloadLink({ href, fileName, children }: DownloadLinkProps) {
  return (
    <a href={href} download={fileName} className={linkButtonClass("secondary")}>
      {children}
    </a>
  );
}
