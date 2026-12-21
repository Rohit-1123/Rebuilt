"use client";
import { useState } from "react";
import { api, label, type Member, type Role } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { Alert, Loading, Shell, useMe } from "@/components/ui";

const ROLES: Role[] = ["inspector", "manager", "owner"];

export default function Team() {
  const { data, error, reload } = useLoad<Member[]>("/members");
  const action = useAction();
  const me = useMe();
  const [issued, setIssued] = useState<Member>();
  const roles = me?.role === "owner" ? ROLES : (["inspector"] as Role[]);

  const change = (request: () => Promise<Member | void>) =>
    action.run(async () => {
      const result = await request();
      setIssued(result?.password ? result : undefined);
      await reload();
    });
  const add = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    change(async () => {
      const made = await api<Member>("/members", "POST", Object.fromEntries(new FormData(form)));
      form.reset();
      return made;
    });
  };

  return (
    <Shell>
      <h1>Team</h1>
      <form onSubmit={add} className="entry grid gap-3 sm:grid-cols-2">
        <label className="field">Email<input name="email" type="email" required /></label>
        <label className="field">Role
          <select name="role">{roles.map((r) => <option key={r} value={r}>{label(r)}</option>)}</select>
        </label>
        <button className="btn btn--primary sm:col-span-2" disabled={action.busy}>Add member</button>
      </form>
      {issued && (
        <p className="mock" role="status">
          Temporary password for {issued.email}: <code className="plate select-all">{issued.password}</code>. It is shown only now.
          Give it to them and ask them to change it under Account.
        </p>
      )}
      <Alert>{action.error}</Alert>
      {!data ? <Loading error={error} retry={reload} /> : (
        <ul className="ruled">
          {data.map((m) => {
            const editable = m.id !== me?.id && (me?.role === "owner" || m.role === "inspector");
            return (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-2">
                <span>{m.email}{m.id === me?.id && " (you)"}</span>
                {!editable ? <span className="chip">{label(m.role)}</span> : (
                  <span className="flex flex-wrap gap-2">
                    <select className="control !w-auto" aria-label={`Role of ${m.email}`} value={m.role} disabled={action.busy}
                            onChange={(e) => change(() => api(`/members/${m.id}`, "PATCH", { role: e.target.value }))}>
                      {roles.map((r) => <option key={r} value={r}>{label(r)}</option>)}
                    </select>
                    <button className="btn" onClick={() => confirm(`Reset the password of ${m.email}?`)
                      && change(() => api(`/members/${m.id}`, "PATCH", { reset_password: true }))}>Reset password</button>
                    <button className="btn" onClick={() => confirm(`Remove ${m.email}? Their email and sign-in are erased.`)
                      && change(() => api(`/members/${m.id}`, "DELETE"))}>Remove</button>
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Shell>
  );
}
