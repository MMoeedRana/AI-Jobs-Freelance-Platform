import type { Metadata } from "next";
import { HiringJobs } from "@/components/hiring/hiring";

export const metadata: Metadata = { title: "Hiring" };

export default function Page() {
  return <HiringJobs />;
}
