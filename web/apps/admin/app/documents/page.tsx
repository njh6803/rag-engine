import type { Metadata } from "next";
import { DocumentsPage } from "../../components/pages/DocumentsPage";

export const metadata: Metadata = {
  title: "문서",
};

export default function Page() {
  return <DocumentsPage />;
}
