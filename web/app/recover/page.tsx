"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useLoad";
import { Alert } from "@/components/ui";
import { SaveCode } from "@/components/SaveCode";

export default function Recover() {
  const { busy, error, run } = useAction();
  const [code, setCode] = useState("");
  const submit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => {
      setCode((await api<{ recovery_code: string }>("/auth/recover", "POST", form)).recovery_code);
    });
  };
  if (code) return (
    <main className="page" style={{ maxWidth: "26rem" }}>
      <h1>Password changed</h1>
      <p>Your old code no longer works. This is the new one.</p>
      <SaveCode code={code} />
      <Link className="btn btn--primary" href="/dashboard">I have saved it</Link>
    </main>
  );
  return (
    <main className="page" style={{ maxWidth: "26rem" }}>
      <h1>Forgot your password?</h1>
      <p>Use the recovery code you saved. If you have none, ask an owner or manager of your organisation to reset your password.</p>
      <form method="post" onSubmit={submit} className="grid gap-4">
        <label className="field">Email<input name="email" type="email" autoComplete="username" required /></label>
        <label className="field">Recovery code<input name="code" autoComplete="off" autoCapitalize="characters" required /></label>
        <label className="field">New password, at least 10 characters<input name="new" type="password" autoComplete="new-password" minLength={10} required /></label>
        <Alert>{error}</Alert>
        <button className="btn btn--primary" disabled={busy}>Change password</button>
      </form>
      <p><Link href="/login">Back to sign in</Link></p>
    </main>
  );
}
