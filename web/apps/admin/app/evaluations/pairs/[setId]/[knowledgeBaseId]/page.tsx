import type { Metadata } from "next";
import { EvaluationPairPage } from "../../../../../components/pages/EvaluationPairPage";

export const metadata: Metadata = {
  title: "검색 평가",
};

interface RouteProps {
  readonly params: Promise<{ readonly setId: string; readonly knowledgeBaseId: string }>;
}

/** 퍼센트 부호가 깨진 조각(`%` 하나만 든 주소)은 풀지 못하니 그대로 쓴다. 화면이 그런 식별자는 없다고 답한다. */
function decoded(id: string): string {
  try {
    return decodeURIComponent(id);
  } catch {
    return id;
  }
}

export default async function Page({ params }: RouteProps) {
  const { setId, knowledgeBaseId } = await params;
  return <EvaluationPairPage setId={decoded(setId)} knowledgeBaseId={decoded(knowledgeBaseId)} />;
}
