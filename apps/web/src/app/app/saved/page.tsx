import type { Metadata } from "next";
import { SavedJobs } from "@/components/market/applications";

export const metadata: Metadata = { title: "Saved jobs" };

export default function Page() {
  return <SavedJobs />;
}
