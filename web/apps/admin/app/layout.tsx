import type { Metadata } from "next";
import type { ReactNode } from "react";
import "../styles/admin.css";

export const metadata: Metadata = {
  title: "관리자 페이지",
};

export default function RootLayout({ children }: { readonly children: ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
