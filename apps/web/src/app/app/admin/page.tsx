import type { Metadata } from "next";
import { Moderation } from "@/components/market/moderation";

export const metadata: Metadata = { title: "Moderation" };

export default function Page() {
  return <Moderation />;
}
