import type { Metadata } from "next";
import { ApplicationsList } from "@/components/market/applications";

export const metadata: Metadata = { title: "Applications" };

export default function Page() {
  return <ApplicationsList />;
}
