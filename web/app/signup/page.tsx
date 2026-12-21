"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useLoad";
import { Alert } from "@/components/ui";

export default function Signup() {
  const { busy, error, run } = useAction();
  const submit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => {
      await api("/auth/signup", "POST", form);
      location.assign("/dashboard");
    });
  };
  return (
    <main className="page" style={{ maxWidth: "26rem" }}>
      <h1>Create your account</h1>
      <form method="post" onSubmit={submit} className="grid gap-4">
        <label className="field">Organisation name<input name="organisation" required maxLength={80} /></label>
        <label className="field">Your email<input name="email" type="email" autoComplete="username" required /></label>
        <label className="field">Password, at least 10 characters<input name="password" type="password" autoComplete="new-password" minLength={10} required /></label>
        <Alert>{error}</Alert>
        <button className="btn btn--primary" disabled={busy}>{busy ? "Creating" : "Create account"}</button>
      </form>
      <p><Link href="/login">Sign in instead</Link></p>
    </main>
  );
}
