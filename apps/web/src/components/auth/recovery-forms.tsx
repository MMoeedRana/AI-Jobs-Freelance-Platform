"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, CircleCheck, Loader2, Mail } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { AuthHeading } from "@/components/auth/auth-shell";
import { Button, ButtonLink } from "@/components/ui/button";
import { Alert, PasswordField, TextField } from "@/components/ui/field";
import { ApiError, authApi } from "@/lib/api";

export function ForgotForm() {
  const [sent, setSent] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<{ email: string }>({
    resolver: zodResolver(z.object({ email: z.email("Enter a valid email address.") })),
  });
  const onSubmit = handleSubmit(async ({ email }) => {
    setError(null);
    try {
      const r = await authApi.forgot(email);
      setSent(r.message);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    }
  });

  return (
    <>
      <AuthHeading
        eyebrow="Account recovery"
        title={<>Forgot your <span className="serif-accent text-ember">password?</span></>}
        sub="Enter your email and we'll send a secure link that expires in 30 minutes."
      />
      {sent ? (
        <div className="space-y-6">
          <Alert tone="success">{sent}</Alert>
          <ButtonLink href="/login" variant="secondary" size="lg" className="w-full">
            Back to sign in
          </ButtonLink>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-5">
          {error && <Alert tone="danger">{error}</Alert>}
          <TextField label="Email" type="email" autoComplete="email" placeholder="you@example.com" error={formState.errors.email?.message} {...register("email")} />
          <Button type="submit" size="lg" className="w-full" loading={formState.isSubmitting} icon={<Mail className="h-4 w-4" />}>
            Send reset link
          </Button>
          <p className="text-center text-[14px] text-ink-2">
            Remembered it? <Link href="/login" className="font-medium text-ink underline decoration-ember decoration-2 underline-offset-4">Sign in</Link>
          </p>
        </form>
      )}
    </>
  );
}

const resetSchema = z
  .object({
    password: z.string().min(10, "Use at least 10 characters.").regex(/[A-Za-z]/, "Include a letter.").regex(/\d/, "Include a number."),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { path: ["confirm"], message: "Passwords don't match." });

export function ResetForm() {
  const params = useSearchParams();
  const router = useRouter();
  const token = params.get("token") ?? "";
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, control, formState } = useForm<z.infer<typeof resetSchema>>({ resolver: zodResolver(resetSchema) });
  const password = useWatch({ control, name: "password" });

  const onSubmit = handleSubmit(async (v) => {
    setError(null);
    try {
      await authApi.reset(token, v.password);
      router.replace("/login?reset=1");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    }
  });

  return (
    <>
      <AuthHeading eyebrow="Account recovery" title={<>Choose a new <span className="serif-accent text-ember">password</span></>} sub="You'll be signed out of every other device for safety." />
      {!token ? (
        <Alert tone="warning">This page needs the link from your reset email. <Link href="/forgot-password" className="underline">Request a new one</Link>.</Alert>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-5">
          {error && <Alert tone="danger">{error}</Alert>}
          <PasswordField label="New password" autoComplete="new-password" showStrength value={password ?? ""} error={formState.errors.password?.message} {...register("password")} />
          <PasswordField label="Confirm password" autoComplete="new-password" error={formState.errors.confirm?.message} {...register("confirm")} />
          <Button type="submit" size="lg" className="w-full" loading={formState.isSubmitting} iconRight={<ArrowRight className="h-4 w-4" />}>
            Update password
          </Button>
        </form>
      )}
    </>
  );
}

export function VerifyEmail() {
  const params = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<{ s: "idle" | "working" | "ok" | "error"; msg?: string }>({ s: token ? "working" : "idle" });
  const ran = useRef(false);

  useEffect(() => {
    if (!token || ran.current) return;
    ran.current = true;
    authApi
      .verify(token)
      .then((r) => setState({ s: "ok", msg: r.message }))
      .catch((e) => setState({ s: "error", msg: e instanceof ApiError ? e.message : "Verification failed." }));
  }, [token]);

  return (
    <>
      <AuthHeading eyebrow="Email verification" title={<>Confirm your <span className="serif-accent text-ember">email</span></>} />
      {state.s === "working" && (
        <p className="flex items-center gap-2 text-ink-2"><Loader2 className="h-4 w-4 animate-spin" /> Verifying your link…</p>
      )}
      {state.s === "ok" && (
        <div className="space-y-6">
          <Alert tone="success"><span className="inline-flex items-center gap-1.5"><CircleCheck className="h-4 w-4" />{state.msg}</span></Alert>
          <ButtonLink href="/app" size="lg" className="w-full">Go to dashboard</ButtonLink>
        </div>
      )}
      {state.s === "error" && (
        <div className="space-y-6">
          <Alert tone="danger">{state.msg}</Alert>
          <ButtonLink href="/app" variant="secondary" size="lg" className="w-full">Request a new link from your dashboard</ButtonLink>
        </div>
      )}
      {state.s === "idle" && <Alert tone="info">Open the link from your verification email to finish.</Alert>}
    </>
  );
}
