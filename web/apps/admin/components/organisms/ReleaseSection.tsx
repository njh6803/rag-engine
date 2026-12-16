// "릴리스" 절(diag-bundle 명세 "화면", 그려 둔 보드 sys-b, sys-m). 첫 줄이 "릴리스 번호"이고 이어서 계약마다 이름과 버전이 한 줄씩
// 선다. 이름과 값은 서버가 준 그대로다(`rag-engine --version` 이 찍는 것과 같다). 좁은 폭(`wide` 미만)에서는 이름 위에 값을 아래로
// 쌓는다. 이 부품은 서버 요청을 모른다.
import { Progress } from "@rag-engine/ui";
import { useId } from "react";
import type { ReleaseInfo } from "../../api/diagnostics";

interface ReleaseSectionProps {
  /** 읽은 릴리스 정보. 아직 읽지 못했으면 null 이다. */
  readonly release: ReleaseInfo | null;
  /** 읽기가 실패하지 않았다. 값이 아직 없을 때만 "읽는 중"으로 그리므로, 값이 있으면 참이어도 쓰이지 않는다. */
  readonly reading: boolean;
}

const ROW =
  "flex flex-col gap-1 border-b border-border px-4 py-3 last:border-b-0 wide:min-h-row wide:flex-row wide:items-center wide:justify-between wide:gap-4 wide:py-0";

export function ReleaseSection({ release, reading }: ReleaseSectionProps) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <h2 id={headingId} className="text-body font-semibold">
        릴리스
      </h2>
      {release === null ? (
        reading ? (
          <Progress value={null} label="릴리스 정보를 읽는 중" />
        ) : null
      ) : (
        <>
          <dl className="m-0 max-w-form-max rounded-l border border-border bg-bg-raised">
            <div className={ROW}>
              <dt className="text-body">릴리스 번호</dt>
              <dd className="m-0 font-mono text-mono">{release.release}</dd>
            </div>
            {release.contracts.map((contract) => (
              <div key={contract.name} className={ROW}>
                <dt className="text-body">{contract.name}</dt>
                <dd className="m-0 font-mono text-mono">{contract.version}</dd>
              </div>
            ))}
          </dl>
          <p className="text-small text-text-muted">
            서버에서 <code className="font-mono text-mono">rag-engine --version</code>을 친 것과
            같습니다. 문제를 알릴 때 릴리스 번호를 함께 적으세요.
          </p>
        </>
      )}
    </section>
  );
}
