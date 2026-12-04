import type { Metadata } from "next";
import { SourcePage } from "../../../../components/pages/SourcePage";

export const metadata: Metadata = {
  title: "원천 설정",
};

interface RouteProps {
  readonly params: Promise<{ readonly name: string }>;
}

/** 퍼센트 부호가 깨진 조각(`%` 하나만 든 주소)은 풀지 못하니 그대로 쓴다. 서버가 그런 이름은 없다고 답한다. */
function decoded(name: string): string {
  try {
    return decodeURIComponent(name);
  } catch {
    return name;
  }
}

// 설정 탭. 원천 화면(`../page.tsx`)과 같은 화면에 탭만 다르다.
export default async function Page({ params }: RouteProps) {
  const { name } = await params;
  return <SourcePage name={decoded(name)} view="settings" />;
}
