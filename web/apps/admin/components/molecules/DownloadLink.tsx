// 내려받기 링크(admin 명세 "화면", 티켓 18). 모양은 단추(`LinkButton`)와 같고, 화면을 옮기지 않고 파일을 받으므로 앱 안의 이동
// 링크(`next/link`)가 아니라 평범한 `<a download>` 다. 서버가 `attachment` 로 내므로 브라우저는 열지 않고 저장한다.
import { linkButtonClass } from "./LinkButton";

/** 링크를 그릴 자리가 없는 곳(메뉴의 항목)에서 같은 내려받기를 시작한다. */
export function startDownload(href: string, fileName: string): void {
  const link = document.createElement("a");
  link.href = href;
  link.download = fileName;
  link.click();
}

interface DownloadLinkProps {
  readonly href: string;
  /** 서버가 이름을 보내지 못했을 때 쓸 이름. 서버의 `Content-Disposition` 이 우선한다. */
  readonly fileName: string;
  /**
   * 화면 읽기용 이름. 같은 글자의 링크가 여러 줄에 서는 목록에서 줄을 가리려고 쓴다(시스템 화면의 "12-13 10:20 진단 묶음
   * 내려받기"). 보이는 글을 이름에 포함해야 한다. 없으면 보이는 글이 이름이다.
   */
  readonly label?: string;
  readonly children: string;
}

export function DownloadLink({ href, fileName, label, children }: DownloadLinkProps) {
  return (
    <a
      href={href}
      download={fileName}
      {...(label === undefined ? {} : { "aria-label": label })}
      className={linkButtonClass("secondary")}
    >
      {children}
    </a>
  );
}
