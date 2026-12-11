import type { Metadata } from "next";
import { BackupsPage } from "../../components/pages/BackupsPage";

export const metadata: Metadata = {
  title: "백업",
};

export default function Page() {
  return <BackupsPage />;
}
