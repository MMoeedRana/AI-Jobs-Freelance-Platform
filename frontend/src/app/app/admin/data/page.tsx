import type { Metadata } from "next";
import { DataAdmin } from "@/components/market/data-admin";

export const metadata: Metadata = { title: "Data & ML" };

export default function Page() {
  return <DataAdmin />;
}
