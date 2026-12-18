import type { Metadata } from "next";
import { GroupsPage } from "../../components/pages/GroupsPage";

export const metadata: Metadata = {
  title: "그룹",
};

export default function Page() {
  return <GroupsPage />;
}
