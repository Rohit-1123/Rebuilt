"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useLoad";
import { Alert } from "@/components/ui";

export default function Login() {
  const { busy, error, run } = useAction();
  const submit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => {
      await api("/auth/login", "POST", form);
      location.assign("/dashboard");
    });
  };
  return (
    <main className="page" style={{ maxWidth: "26rem" }}>
      <h1>Sign in to Rebuilt</h1>
      <form method="post" onSubmit={submit} className="grid gap-4">
        <label className="field">Email<input name="email" type="email" autoComplete="username" required /></label>
        <label className="field">Password<input name="password" type="password" autoComplete="current-password" required /></label>
        <Alert>{error}</Alert>
        <button className="btn btn--primary" disabled={busy}>{busy ? "Signing in" : "Sign in"}</button>
      </form>
      <p><Link href="/recover">Forgot your password?</Link></p>
      <p className="muted">New here?</p>
      <Link href="/signup" className="btn">Create new account</Link>
    </main>
  );
}
