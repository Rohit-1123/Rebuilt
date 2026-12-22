"use client";
import { useState } from "react";
import { SEVERITIES, api, label, money, type Finding } from "@/lib/api";
import { useAction } from "@/lib/useLoad";
import { Alert, useMe } from "@/components/ui";

/** Severity and repair cost of one reviewed finding. */
export default function Assess({ finding: f, name, reload }: { finding: Finding; name: string; reload: () => Promise<void> }) {
  const currency = useMe()?.currency;
  const action = useAction();
  const [editing, setEditing] = useState(false);
  const submit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const { severity, cost } = Object.fromEntries(new FormData(e.currentTarget));
    action.run(async () => {
      await api(`/findings/${f.id}/assessment`, "PUT",
        { severity: severity || null, repair_cost: cost === "" ? null : Math.round(Number(cost) * 100) });
      await reload();
      setEditing(false);
    });
  };
  const known = [f.severity && label(f.severity), f.repair_cost !== null && money(f.repair_cost, currency)].filter(Boolean);
  if (!editing) return (
    <div className="flex flex-wrap items-center gap-2">
      {known.length > 0 && <span>{known.join(", ")}</span>}
      <button className="btn" aria-label={`Severity and cost of ${name}`} onClick={() => setEditing(true)}>
        {known.length ? "Change severity or cost" : "Add severity and cost"}
      </button>
    </div>
  );
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
      <label className="field">Severity
        <select name="severity" defaultValue={f.severity ?? ""}>
          <option value="">Not set</option>
          {SEVERITIES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
        </select>
      </label>
      <label className="field">Repair cost{currency ? `, ${currency}` : ""}
        <input name="cost" type="number" min={0} max={10000000} step="0.01" inputMode="decimal"
               defaultValue={f.repair_cost === null ? "" : f.repair_cost / 100} /></label>
      <button className="btn btn--primary" disabled={action.busy}>Save</button>
      <button type="button" className="btn" onClick={() => setEditing(false)}>Cancel</button>
      <Alert>{action.error}</Alert>
    </form>
  );
}
