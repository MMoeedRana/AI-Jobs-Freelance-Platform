"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { AuthHeading } from "@/components/auth/auth-shell";
import { Button } from "@/components/ui/button";
import { Alert, PasswordField, TextField } from "@/components/ui/field";
import { ApiError, authApi } from "@/lib/api";

const schema = z.object({
  email: z.email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});
type Values = z.infer<typeof schema>;

function safeNext(next: string | null) {
  return next && next.startsWith("/app") && !next.startsWith("//") ? next : "/app";
}

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  const onSubmit = handleSubmit(async (v) => {
    setError(null);
    try {
      await authApi.login(v.email, v.password);
      router.replace(safeNext(params.get("next")));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    }
  });

  return (
    <>
      <AuthHeading
        eyebrow="Welcome back"
        title={
          <>
            Sign in to <span className="serif-accent text-ember">Nuvra</span>
          </>
        }
        sub="Pick up where you left off — your matches and applications are waiting."
      />
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        {params.get("reset") === "1" && <Alert tone="success">Password updated. Sign in with your new password.</Alert>}
        {error && <Alert tone="danger">{error}</Alert>}
        <TextField label="Email" type="email" autoComplete="email" placeholder="you@example.com" error={errors.email?.message} {...register("email")} />
        <div>
          <PasswordField label="Password" autoComplete="current-password" placeholder="••••••••••" error={errors.password?.message} {...register("password")} />
          <div className="mt-2 text-right">
            <Link href="/forgot-password" className="text-[13px] text-ink-2 underline-offset-4 hover:text-ink hover:underline">
              Forgot password?
            </Link>
          </div>
        </div>
        <Button type="submit" size="lg" className="w-full" loading={isSubmitting} iconRight={<ArrowRight className="h-4 w-4" />}>
          Sign in
        </Button>
      </form>
      <p className="mt-8 text-center text-[14px] text-ink-2">
        New to Nuvra?{" "}
        <Link href="/register" className="font-medium text-ink underline decoration-ember decoration-2 underline-offset-4">
          Create an account
        </Link>
      </p>
    </>
  );
}
