import type { Metadata } from "next";
import { ResumeCentre } from "@/components/market/resume";

export const metadata: Metadata = { title: "Resume centre" };

export default function Page() {
  return <ResumeCentre />;
}
