"use client";
import Link from "next/link";
import { api, when, type Dispute } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { Alert, Loading, Shell, canManage, useMe } from "@/components/ui";

export default function Disputes() {
  const { data, error, reload } = useLoad<Dispute[]>("/disputes");
  const action = useAction();
  const me = useMe();
  const resolve = (e: React.FormEvent<HTMLFormElement>, id: string) => {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget));
    action.run(async () => { await api(`/disputes/${id}/resolve`, "POST", form); await reload(); });
  };
  return (
    <Shell>
      <h1>Disputes</h1>
      <Alert>{action.error}</Alert>
      {!data ? <Loading error={error} retry={reload} /> : data.length === 0 ? (
        <p className="muted">No disputes. Raise one from a completed inspection.</p>
      ) : (
        <ul className="ruled">
          {data.map((d) => (
            <li key={d.id} className="grid gap-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Link href={`/inspections/${d.inspection_id}`}>Inspection, raised {when(d.created_at)}</Link>
                <span className={`chip ${d.status === "open" ? "chip--warn" : "chip--good"}`}>{d.status === "open" ? "Open" : "Resolved"}</span>
              </div>
              <p>{d.reason}</p>
              {d.resolution && <p className="muted">Resolution: {d.resolution}</p>}
              {d.status === "open" && canManage(me) && (
                <form onSubmit={(e) => resolve(e, d.id)} className="grid gap-2">
                  <label className="field">Resolution<textarea name="resolution" required maxLength={2000} /></label>
                  <button className="btn" disabled={action.busy}>Resolve dispute</button>
                </form>
              )}
            </li>
          ))}
        </ul>
      )}
    </Shell>
  );
}
