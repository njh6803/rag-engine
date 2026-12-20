"use client";

// 검색 결과 카드 하나(admin 명세 "검색 시험", 보드 try). 순위와 점수, 문서 제목(문서 화면으로 가는 링크), 원천과 문서 키, 근거 위치와 조각이
// 속한 그룹 이름, 조각 글, 문서의 갱신 시각이다. 조각 글은 세 줄까지만 보이고 "더 보기"로 펼친다. 펼치면 "문서 화면에서 이 조각 보기" 링크가 선다.
// 펼침은 카드마다 화면 안의 상태이고 저장하지 않는다. 서버가 준 글은 글자로만 그린다.
import { Card } from "@rag-engine/ui";
import Link from "next/link";
import { useState } from "react";
import type { SearchHit } from "../../api/search";
import { locationLine } from "../../format/documents";
import { scoreText } from "../../format/search";
import { monthDayTime } from "../../format/time";

interface SearchResultCardProps {
  readonly hit: SearchHit;
}

export function SearchResultCard({ hit }: SearchResultCardProps) {
  const [open, setOpen] = useState(false);
  const where = locationLine(hit.location);
  const documentHref = `/documents/${hit.document_id}`;
  return (
    <Card as="article" padding="4">
      <div className="flex items-center gap-3 text-small">
        <span className="font-mono text-mono font-medium">{String(hit.rank)}위</span>
        <span className="font-mono text-mono">점수 {scoreText(hit.score)}</span>
      </div>
      <Link
        href={documentHref}
        className="w-fit text-body font-medium text-accent hover:text-text wrap-anywhere"
      >
        {hit.title}
      </Link>
      <p className="text-small text-text-muted wrap-anywhere">
        <span className="font-mono text-mono">{hit.source}</span>, 키{" "}
        <span className="font-mono text-mono">{hit.key}</span>
      </p>
      <p className="flex flex-wrap items-center gap-3 text-small wrap-anywhere">
        {where === "" ? null : <span>{where}</span>}
        <span className="text-text-muted">{hit.group}</span>
      </p>
      <p className={`text-body wrap-anywhere ${open ? "" : "line-clamp-3"}`}>{hit.text}</p>
      <div className="flex flex-wrap items-center gap-4 text-small">
        {open ? (
          <Link href={documentHref} className="text-accent hover:text-text">
            문서 화면에서 이 조각 보기
          </Link>
        ) : null}
        <span className="text-text-muted">
          갱신 <span className="font-mono text-mono">{monthDayTime(hit.updated_at)}</span>
        </span>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => {
            setOpen(!open);
          }}
          className="ml-auto border-0 bg-transparent p-0 text-small text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
        >
          {open ? "접기" : "더 보기"}
        </button>
      </div>
    </Card>
  );
}
