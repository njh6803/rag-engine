// 문서 하나의 "원본" 탭 안(admin 명세 "화면", 그려 둔 보드 doc-original과 doc-original-states). 원본을 한 번 불러 본 결과(`probe`)에
// 따라 여섯 모양 가운데 하나를 그린다. 확인 중, PDF 는 같은 출처의 뷰어(`<iframe>`), 그 밖의 형식은 "이 형식은 화면에서 볼 수 없습니다"와
// 내려받기, 원천의 파일이 마지막 동기화 뒤에 바뀌었거나 사라진 것(409 `original_changed`)은 그 말, 원천을 읽지 못한 것(503
// `source_unreadable`)은 그려 둔 경고, 그 밖의 실패는 실패 알림이다. 이 부품은 요청을 모른다. 서버가 준 글은 글자로만 그린다.
//
// 뷰어 `<iframe>` 에는 `sandbox` 를 두지 않는다. 뷰어는 같은 출처에서 원본을 쿠키로 읽어야 하므로 `allow-same-origin` 이 필요하고,
// 스크립트를 쓰는 뷰어에 `allow-same-origin` 과 `allow-scripts` 를 함께 주면 샌드박스가 스스로를 벗겨 낼 수 있어 막는 힘이 없다.
// 막는 것은 뷰어 파일 응답의 `Content-Security-Policy` 와 뷰어가 PDF 의 스크립트를 돌리지 않게 한 설정이다(`public/pdfjs/`).

import { Alert } from "@rag-engine/ui";
import { RequestFailure, describeFailure } from "../../api/failure";
import type { OriginalProbe } from "../../hooks/queries/documents/original";
import { DownloadLink } from "../molecules/DownloadLink";
import { FailureAlert } from "../molecules/FailureAlert";

interface OriginalPanelProps {
  readonly probe: OriginalProbe;
  /** 원본을 뷰어로 띄울 수 있는 형식인가. PDF 뿐이다. */
  readonly pdf: boolean;
  /** 뷰어를 여는 주소(쪽 번호가 붙을 수 있다). */
  readonly viewerSrc: string;
  /** 내려받기 주소. */
  readonly downloadHref: string;
  /** 내려받기 링크의 이름. */
  readonly fileName: string;
  /** 가져오는 원천의 폴더. 모르면 null 이다. */
  readonly folder: string | null;
}

function codeOf(error: unknown): string | null {
  return error instanceof RequestFailure && error.problem !== null ? error.problem.code : null;
}

function CannotShow({ href, fileName }: { readonly href: string; readonly fileName: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-8 text-center">
      <svg
        width="20"
        height="20"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        className="text-text-muted"
      >
        <path
          vectorEffect="non-scaling-stroke"
          d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"
        />
        <path vectorEffect="non-scaling-stroke" d="M14 2v4a2 2 0 0 0 2 2h4" />
        <path vectorEffect="non-scaling-stroke" d="M10 9H8" />
        <path vectorEffect="non-scaling-stroke" d="M16 13H8" />
        <path vectorEffect="non-scaling-stroke" d="M16 17H8" />
      </svg>
      <p className="text-body text-text-muted">
        이 형식은 화면에서 볼 수 없습니다. 내려받아 여세요.
      </p>
      <DownloadLink href={href} fileName={fileName}>
        원본 내려받기
      </DownloadLink>
      <p className="text-small text-text-muted">
        원본 탭에서 띄우는 것은 PDF뿐입니다. DOCX와 HWPX는 파싱 결과 탭에서 읽힌 글을 봅니다.
      </p>
    </div>
  );
}

function Unreadable({ folder }: { readonly folder: string | null }) {
  return (
    <Alert tone="warning" title="원본을 읽지 못했습니다">
      <div className="flex flex-col gap-1">
        <p className="text-body">
          {folder === null ? (
            "서버에서 원천의 폴더가 보이지 않아 원본을 띄우지 못했습니다."
          ) : (
            <>
              서버에서 폴더 <span className="font-mono text-mono">{folder}</span>가 보이지 않아
              원본을 띄우지 못했습니다.
            </>
          )}{" "}
          파싱 결과와 조각은 색인에 있어 그대로 봅니다.
        </p>
        <p className="text-small text-text-muted">
          폴더가 다시 붙으면 다른 탭에 갔다가 이 탭을 다시 여세요. 원천 화면의 연결 확인으로 폴더가
          보이는지 먼저 볼 수 있습니다.
        </p>
      </div>
    </Alert>
  );
}

function Failed({ error, folder }: { readonly error: unknown; readonly folder: string | null }) {
  const code = codeOf(error);
  if (code === "source_unreadable") {
    return <Unreadable folder={folder} />;
  }
  const { message, requestId } = describeFailure(error);
  if (code === "original_changed") {
    return (
      <Alert tone="warning" title="원본이 바뀌었습니다">
        <div className="flex flex-col gap-1">
          <p className="text-body">{message}</p>
          <p className="text-small text-text-muted">
            파싱 결과와 조각은 색인에 있어 그대로 봅니다.
          </p>
        </div>
      </Alert>
    );
  }
  return <FailureAlert title="원본을 읽지 못했습니다" message={message} requestId={requestId} />;
}

export function OriginalPanel({
  probe,
  pdf,
  viewerSrc,
  downloadHref,
  fileName,
  folder,
}: OriginalPanelProps) {
  if (probe.state === "checking") {
    return <p className="px-6 py-4 text-body text-text-muted">원본을 확인하는 중입니다.</p>;
  }
  if (probe.state === "failed") {
    return (
      <div className="p-4">
        <Failed error={probe.error} folder={folder} />
      </div>
    );
  }
  if (!pdf) {
    return <CannotShow href={downloadHref} fileName={fileName} />;
  }
  return (
    <div className="flex flex-col">
      <iframe
        title="원본 PDF"
        src={viewerSrc}
        className="block h-pane-max w-full border-0 bg-bg-raised"
      />
      <div className="flex justify-end border-t border-border px-4 py-2">
        <DownloadLink href={downloadHref} fileName={fileName}>
          원본 내려받기
        </DownloadLink>
      </div>
    </div>
  );
}
