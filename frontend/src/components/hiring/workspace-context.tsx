"use client";

import { Building2 } from "lucide-react";
import { useState, useSyncExternalStore } from "react";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { EmptyState, SelectField, toast } from "@/components/ui/kit";
import { useAuth, useUser } from "@/lib/auth-context";
import { marketApi } from "@/lib/market";
import type { OrganizationSummary } from "@/lib/api";
import { errorMessage } from "@/lib/use-api";

const KEY = "nv:org";
const listeners = new Set<() => void>();

function readSelected() {
  return typeof window === "undefined" ? null : localStorage.getItem(KEY);
}

export function selectWorkspace(id: string) {
  localStorage.setItem(KEY, id);
  listeners.forEach((l) => l());
}

/** The workspace the user is acting in (persisted per browser; falls back to the first). */
export function useWorkspace(): OrganizationSummary | null {
  const user = useUser();
  const selected = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    readSelected,
    () => null,
  );
  if (!user || user.organizations.length === 0) return null;
  return user.organizations.find((o) => o.id === selected) ?? user.organizations[0]!;
}

export const canHire = (role?: string | null) => ["owner", "admin", "recruiter"].includes(role ?? "");
export const canClient = (role?: string | null) => ["owner", "admin", "client_manager"].includes(role ?? "");
export const canAdmin = (role?: string | null) => ["owner", "admin"].includes(role ?? "");

export function WorkspaceSwitcher() {
  const user = useUser();
  const ws = useWorkspace();
  if (!user || user.organizations.length < 2 || !ws) return null;
  return (
    <SelectField
      label="Workspace"
      className="w-full sm:w-64"
      value={ws.id}
      onChange={(e) => selectWorkspace(e.target.value)}
      options={user.organizations.map((o) => ({ value: o.id, label: `${o.name} · ${o.role.replace("_", " ")}` }))}
    />
  );
}

export function NoWorkspace({ purpose }: { purpose: string }) {
  const { reload } = useAuth();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const create = async () => {
    if (name.trim().length < 2) return;
    setBusy(true);
    try {
      const org = await marketApi.createOrg(name.trim(), "hybrid");
      selectWorkspace(org.id);
      await reload();
      toast("Workspace created.");
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <EmptyState
      icon={<Building2 className="h-5 w-5" />}
      title="Create a workspace first"
      body={`A workspace holds your team, listings and candidates. You need one to ${purpose}.`}
      action={
        <form
          className="flex w-full max-w-sm flex-col gap-2 text-left sm:flex-row sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            void create();
          }}
        >
          <TextField className="flex-1" label="Workspace name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Company or team name" />
          <Button type="submit" loading={busy}>Create</Button>
        </form>
      }
    />
  );
}
