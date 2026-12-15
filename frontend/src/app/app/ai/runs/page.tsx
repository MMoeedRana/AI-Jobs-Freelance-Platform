import type { Metadata } from "next";
import { RunsList } from "@/components/ai/runs";

export const metadata: Metadata = { title: "AI activity" };

export default function Page() {
  return <RunsList />;
}
