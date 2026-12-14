import type { Metadata } from "next";
import { Suspense } from "react";
import { MessagesPage } from "@/components/market/messages";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Messages" };

export default function Page() {
  return (
    <Suspense fallback={<ListSkeleton rows={3} />}>
      <MessagesPage />
    </Suspense>
  );
}
