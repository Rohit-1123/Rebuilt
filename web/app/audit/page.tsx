"use client";
import { useState } from "react";
import { label, when, type AuditEntry } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";
import { Loading, Shell } from "@/components/ui";

export default function Audit() {
  const [offset, setOffset] = useState(0);
  const { data, error, reload } = useLoad<AuditEntry[]>(`/audit?offset=${offset}`);
  return (
    <Shell>
      <h1>Audit log</h1>
      {!data ? <Loading error={error} retry={reload} /> : data.length === 0 ? <p className="muted">No more entries.</p> : (
        <ul className="ruled">
          {data.map((e) => (
            <li key={e.id} className="flex flex-wrap justify-between gap-2">
              <span>{label(e.action.replace(".", " "))}{Object.keys(e.detail).length > 0 && (
                <span className="muted"> ({Object.entries(e.detail).map(([k, v]) => `${k}: ${v}`).join(", ")})</span>
              )}</span>
              <span className="muted">{e.email ?? "Unknown user"}, {when(e.created_at)}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="flex gap-2">
        <button className="btn" disabled={offset === 0} onClick={() => setOffset(offset - 50)}>Newer</button>
        <button className="btn" disabled={!data || data.length < 50} onClick={() => setOffset(offset + 50)}>Older</button>
      </div>
    </Shell>
  );
}
