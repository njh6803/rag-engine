import type { Metadata } from "next";
import { EvaluationSetPage } from "../../../../components/pages/EvaluationSetPage";

export const metadata: Metadata = {
  title: "검색 평가",
};

interface RouteProps {
  readonly params: Promise<{ readonly id: string }>;
}

/** 퍼센트 부호가 깨진 조각(`%` 하나만 든 주소)은 풀지 못하니 그대로 쓴다. 서버가 그런 식별자는 없다고 답한다. */
function decoded(id: string): string {
  try {
    return decodeURIComponent(id);
  } catch {
    return id;
  }
}

// 주소의 식별자 조각은 퍼센트 부호가 풀리지 않은 채 올 수 있어, 서버에 부를 값으로 풀어 화면에 넘긴다.
export default async function Page({ params }: RouteProps) {
  const { id } = await params;
  return <EvaluationSetPage id={decoded(id)} />;
}
