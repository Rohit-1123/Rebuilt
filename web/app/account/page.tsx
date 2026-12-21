"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useLoad";
import { Alert, Shell, useMe } from "@/components/ui";

export default function Account() {
  const me = useMe();
  const password = useAction();
  const erase = useAction();
  const [changed, setChanged] = useState(false);

  const change = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setChanged(false);
    password.run(async () => {
      await api("/auth/password", "POST", Object.fromEntries(new FormData(form)));
      form.reset();
      setChanged(true);
    });
  };
  const remove = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget));
    if (!confirm("Delete the organisation, every inspection and every photo? This cannot be undone.")) return;
    erase.run(async () => {
      await api("/organisation", "DELETE", form);
      location.assign("/signup");
    });
  };

  return (
    <Shell>
      <h1>Account</h1>
      <p>{me?.email} <span className="chip">{me?.role}</span></p>
      <h2>Change password</h2>
      <form method="post" onSubmit={change} className="grid gap-3">
        <label className="field">Current password<input name="current" type="password" autoComplete="current-password" required /></label>
        <label className="field">New password, at least 10 characters<input name="new" type="password" autoComplete="new-password" minLength={10} required /></label>
        <Alert>{password.error}</Alert>
        {changed && <p role="status">Password changed. Other devices are signed out.</p>}
        <button className="btn" disabled={password.busy}>Change password</button>
      </form>
      {me?.role === "owner" && (
        <>
          <h2>Delete organisation</h2>
          <p>This erases every vehicle, inspection, photo, report and account. Backups keep a copy for up to 14 days.</p>
          <form method="post" onSubmit={remove} className="grid gap-3">
            <label className="field">Type the organisation name, {me.organisation}<input name="organisation" required /></label>
            <label className="field">Your password<input name="password" type="password" autoComplete="current-password" required /></label>
            <Alert>{erase.error}</Alert>
            <button className="btn" disabled={erase.busy}>Delete organisation</button>
          </form>
        </>
      )}
    </Shell>
  );
}
