"use client";
import { useRef, useState } from "react";
import { api, when, type Inspection, type Point } from "@/lib/api";
import { useAction } from "@/lib/useLoad";
import { Alert } from "@/components/ui";

type Props = { data: Inspection; reload: () => Promise<void> };

export function HandoverForm({ data, reload }: Props) {
  const action = useAction();
  const [saved, setSaved] = useState(false);
  const submit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const { odometer, fuel, ...text } = Object.fromEntries(new FormData(e.currentTarget));
    action.run(async () => {
      await api(`/inspections/${data.id}/handover`, "PUT",
        { ...text, odometer: odometer ? Number(odometer) : null, fuel: fuel ? Number(fuel) : null });
      await reload();
      setSaved(true);
    });
  };
  return (
    <form onSubmit={submit} onChange={() => setSaved(false)} className="entry grid gap-3 sm:grid-cols-2">
      <label className="field">Customer name<input name="customer_name" maxLength={120} defaultValue={data.customer_name ?? ""} /></label>
      <label className="field">Booking number<input name="booking_ref" maxLength={80} defaultValue={data.booking_ref ?? ""} /></label>
      <label className="field">Odometer<input name="odometer" type="number" min={0} max={9999999} defaultValue={data.odometer ?? ""} /></label>
      <label className="field">Fuel
        <select name="fuel" defaultValue={data.fuel ?? ""}>
          <option value="">Not recorded</option>
          {["Empty", "1/8", "1/4", "3/8", "1/2", "5/8", "3/4", "7/8", "Full"].map((t, i) => <option key={t} value={i}>{t}</option>)}
        </select>
      </label>
      <label className="field sm:col-span-2">Notes<textarea name="notes" maxLength={2000} defaultValue={data.notes ?? ""} /></label>
      <div className="sm:col-span-2 grid gap-2">
        <Alert>{action.error}</Alert>
        <button className="btn" disabled={action.busy}>Save details</button>
        {saved && <p role="status">Details saved.</p>}
      </div>
    </form>
  );
}

export function HandoverFacts({ data }: { data: Inspection }) {
  const facts = [["Customer", data.customer_name], ["Booking", data.booking_ref], ["Odometer", data.odometer?.toLocaleString()],
    ["Fuel", data.fuel === null ? null : `${data.fuel}/8`], ["Notes", data.notes]].filter(([, v]) => v);
  if (!facts.length) return <p className="muted">No handover details were recorded.</p>;
  return (
    <dl className="entry m-0 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
      {facts.map(([name, value]) => (
        <div key={name} className="contents"><dt className="muted">{name}</dt><dd className="m-0 whitespace-pre-wrap break-words">{value}</dd></div>
      ))}
    </dl>
  );
}

const Strokes = ({ strokes }: { strokes: Point[][] }) => (
  <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true">
    {strokes.map((s, i) => <polyline key={i} points={(s.length === 1 ? [s[0], [s[0][0] + 0.003, s[0][1]]] : s).join(" ")} />)}
  </svg>
);

export function Signature({ data, reload }: Props) {
  const action = useAction();
  const [strokes, setStrokes] = useState<Point[][]>([]);
  const drawing = useRef(false);

  if (data.signed_at && data.signature) return (
    <figure className="m-0 grid gap-1">
      <div className="signature" role="img" aria-label={`Signature of ${data.signed_name}`}><Strokes strokes={data.signature} /></div>
      <figcaption className="muted">Signed by {data.signed_name}, {when(data.signed_at)}</figcaption>
    </figure>
  );
  const at = (e: React.PointerEvent<HTMLDivElement>): Point => {
    const r = e.currentTarget.getBoundingClientRect();
    const clamp = (v: number) => Math.round(Math.min(1, Math.max(0, v)) * 10000) / 10000;
    return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)];
  };
  const submit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const { name } = Object.fromEntries(new FormData(e.currentTarget));
    action.run(async () => {
      await api(`/inspections/${data.id}/signature`, "POST", { name, strokes });
      await reload();
    });
  };
  const points = strokes.reduce((n, s) => n + s.length, 0);
  return (
    <form onSubmit={submit} className="entry grid gap-3">
      <p>Ask the customer to check the damage and details above, then sign. A signature cannot be changed.</p>
      <div className="signature signature--open" role="img" aria-label="Signature box: draw with a finger, pen or mouse"
           onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); drawing.current = true; const p = at(e); setStrokes((s) => [...s, [p]]); }}
           onPointerMove={(e) => { if (!drawing.current) return; const p = at(e);
             setStrokes((s) => s[s.length - 1].length >= 2000 ? s : [...s.slice(0, -1), [...s[s.length - 1], p]]); }}
           onPointerUp={() => { drawing.current = false; }} onPointerCancel={() => { drawing.current = false; }}>
        <Strokes strokes={strokes} />
      </div>
      <label className="field">Name of the person signing<input name="name" required maxLength={80} defaultValue={data.customer_name ?? ""} /></label>
      <Alert>{action.error}</Alert>
      <div className="flex flex-wrap gap-2">
        <button className="btn btn--primary" disabled={points < 5 || action.busy}>Save signature</button>
        <button type="button" className="btn" disabled={!strokes.length} onClick={() => setStrokes([])}>Clear</button>
      </div>
    </form>
  );
}
