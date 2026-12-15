import type { Metadata } from "next";
import { Suspense } from "react";
import { InterviewCoach } from "@/components/ai/interview";
import { ListSkeleton } from "@/components/ui/kit";

export const metadata: Metadata = { title: "Interview coach" };

export default function Page({ searchParams }: PageProps<"/app/interview">) {
  return (
    <Suspense fallback={<ListSkeleton rows={3} />}>
      {searchParams.then((sp) => {
        const job = typeof sp.job === "string" ? sp.job : undefined;
        return <InterviewCoach key={job ?? "free"} jobId={job} />;
      })}
    </Suspense>
  );
}
