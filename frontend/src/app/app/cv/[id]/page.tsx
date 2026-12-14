import type { Metadata } from "next";
import { Suspense } from "react";
import { ResumeReview } from "@/components/market/resume";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Review CV" };

export default function Page({ params }: PageProps<"/app/cv/[id]">) {
  return <Suspense fallback={<ListSkeleton rows={4} />}>{params.then(({ id }) => <ResumeReview id={id} />)}</Suspense>;
}
