import type { Metadata } from "next";
import { KnowledgeBasesPage } from "../../components/pages/KnowledgeBasesPage";

export const metadata: Metadata = {
  title: "지식베이스",
};

export default function Page() {
  return <KnowledgeBasesPage />;
}
