import type { Metadata } from "next";
import { Suspense } from "react";
import { HelpArticle } from "@/components/ai/help";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Help centre" };

export default function Page({ params }: PageProps<"/app/help/[slug]">) {
  return <Suspense fallback={<ListSkeleton rows={3} />}>{params.then(({ slug }) => <HelpArticle slug={slug} />)}</Suspense>;
}
