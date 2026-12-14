"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, Briefcase, Check, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { AuthHeading } from "@/components/auth/auth-shell";
import { Button } from "@/components/ui/button";
import { Alert, Checkbox, PasswordField, TextField } from "@/components/ui/field";
import { ApiError, authApi, type AccountType } from "@/lib/api";
import { cn } from "@/lib/utils";

const schema = z
  .object({
    account_type: z.enum(["talent", "employer"]),
    full_name: z.string().trim().min(2, "Enter your full name.").max(120),
    email: z.email("Enter a valid email address."),
    organization_name: z.string().trim().max(160).optional(),
    password: z
      .string()
      .min(10, "Use at least 10 characters.")
      .max(128)
      .regex(/[A-Za-z]/, "Include at least one letter.")
      .regex(/\d/, "Include at least one number."),
    accept_terms: z.boolean().refine((v) => v, "Please accept the Terms and Privacy Policy."),
    ai_processing_consent: z.boolean(),
    marketing_consent: z.boolean(),
  })
  .superRefine((v, ctx) => {
    if (v.account_type === "employer" && (!v.organization_name || v.organization_name.length < 2)) {
      ctx.addIssue({ code: "custom", path: ["organization_name"], message: "Name your company or workspace." });
    }
  });
type Values = z.infer<typeof schema>;

const roles: { value: AccountType; title: string; body: string; icon: typeof Sparkles }[] = [
  { value: "talent", title: "I'm looking for work", body: "Jobs & freelance projects", icon: Sparkles },
  { value: "employer", title: "I'm hiring", body: "Post roles & projects", icon: Briefcase },
];

export function RegisterForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    control,
    setValue,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      account_type: params.get("type") === "employer" ? "employer" : "talent",
      accept_terms: false,
      ai_processing_consent: true,
      marketing_consent: false,
    },
  });
  const type = useWatch({ control, name: "account_type" });
  const password = useWatch({ control, name: "password" });

  const onSubmit = handleSubmit(async (v) => {
    setError(null);
    try {
      await authApi.register({
        ...v,
        organization_name: v.account_type === "employer" ? v.organization_name : undefined,
      });
      router.replace("/app?welcome=1");
    } catch (e) {
      if (e instanceof ApiError) {
        const fields = e.fieldErrors();
        Object.entries(fields).forEach(([k, m]) => setFieldError(k as keyof Values, { message: m }));
        if (e.code === "email_taken") setFieldError("email", { message: e.message });
        else if (!Object.keys(fields).length) setError(e.message);
      } else setError("Something went wrong. Please try again.");
    }
  });

  return (
    <>
      <AuthHeading
        eyebrow="Create your account"
        title={
          <>
            Start your <span className="serif-accent text-ember">next</span> chapter
          </>
        }
        sub="Free for talent. One account works for jobs and freelance projects."
      />
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        {error && <Alert tone="danger">{error}</Alert>}

        <fieldset>
          <legend className="mb-2 text-[13px] font-medium text-ink-2">I want to…</legend>
          <div className="grid grid-cols-1 gap-2.5 xs:grid-cols-2">
            {roles.map((r) => {
              const active = type === r.value;
              return (
                <label
                  key={r.value}
                  className={cn(
                    "relative flex cursor-pointer flex-col gap-3 rounded-2xl border p-4 transition-[border-color,background-color,box-shadow] duration-500 ease-(--ease-silk)",
                    active ? "border-ink bg-ink text-surface shadow-(--shadow-ink)" : "border-line-strong bg-surface hover:border-ink/40",
                  )}
                >
                  <input
                    type="radio"
                    value={r.value}
                    className="sr-only"
                    checked={active}
                    onChange={() => setValue("account_type", r.value, { shouldValidate: false })}
                  />
                  <span className={cn("grid h-9 w-9 place-items-center rounded-xl transition-colors duration-500", active ? "bg-ember text-white" : "bg-surface-2 text-ink")}>
                    <r.icon className="h-4 w-4" />
                  </span>
                  <span>
                    <span className="block text-[14px] font-medium">{r.title}</span>
                    <span className={cn("block text-[12.5px]", active ? "text-surface/60" : "text-ink-3")}>{r.body}</span>
                  </span>
                  <span
                    className={cn(
                      "absolute right-3 top-3 grid h-5 w-5 place-items-center rounded-full transition-all duration-500 ease-(--ease-spring)",
                      active ? "scale-100 bg-surface text-ink" : "scale-0",
                    )}
                  >
                    <Check className="h-3 w-3" strokeWidth={3} />
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>

        <TextField label="Full name" autoComplete="name" placeholder="Ayesha Khan" error={errors.full_name?.message} {...register("full_name")} />
        <AnimatePresence initial={false}>
          {type === "employer" && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
              className="overflow-hidden"
            >
              <TextField
                label="Company or workspace name"
                autoComplete="organization"
                placeholder="Indus Robotics"
                error={errors.organization_name?.message}
                {...register("organization_name")}
              />
            </motion.div>
          )}
        </AnimatePresence>
        <TextField label="Email" type="email" autoComplete="email" placeholder="you@example.com" error={errors.email?.message} {...register("email")} />
        <PasswordField
          label="Password"
          autoComplete="new-password"
          placeholder="At least 10 characters"
          showStrength
          value={password ?? ""}
          error={errors.password?.message}
          {...register("password")}
        />

        <div className="space-y-3 rounded-2xl bg-surface-2 p-4">
          <Checkbox
            label={
              <>
                I agree to the <Link href="/#" className="text-ink underline underline-offset-2">Terms</Link> and{" "}
                <Link href="/#" className="text-ink underline underline-offset-2">Privacy Policy</Link>.
              </>
            }
            error={errors.accept_terms?.message}
            {...register("accept_terms")}
          />
          <Checkbox label="Let AI assist with my CV and drafts (you can change this anytime)." {...register("ai_processing_consent")} />
          <Checkbox label="Send me occasional product updates." {...register("marketing_consent")} />
        </div>

        <Button type="submit" size="lg" className="w-full" loading={isSubmitting} iconRight={<ArrowRight className="h-4 w-4" />}>
          Create account
        </Button>
      </form>
      <p className="mt-8 text-center text-[14px] text-ink-2">
        Already have an account?{" "}
        <Link href="/login" className="font-medium text-ink underline decoration-ember decoration-2 underline-offset-4">
          Sign in
        </Link>
      </p>
    </>
  );
}
