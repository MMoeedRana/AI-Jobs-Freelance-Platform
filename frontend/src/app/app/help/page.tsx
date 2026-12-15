import type { Metadata } from "next";
import { HelpCentre } from "@/components/ai/help";

export const metadata: Metadata = { title: "Help centre" };

export default function Page() {
  return <HelpCentre />;
}
