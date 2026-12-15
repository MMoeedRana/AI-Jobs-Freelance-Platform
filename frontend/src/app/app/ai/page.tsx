import type { Metadata } from "next";
import { AskNuvra } from "@/components/ai/ask";

export const metadata: Metadata = { title: "Ask Nuvra AI" };

export default function Page() {
  return <AskNuvra />;
}
