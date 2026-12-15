import type { Metadata } from "next";
import { CareerAssistant } from "@/components/ai/assistant";

export const metadata: Metadata = { title: "Career coach" };

export default function Page() {
  return <CareerAssistant />;
}
