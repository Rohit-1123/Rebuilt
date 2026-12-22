"use client";
import { useParams } from "next/navigation";
import { ANGLES, api, label, money, type Comparison, type Inspection, type Verdict } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import Assess from "@/components/Assess";
import { Alert, Loading, MockBanner, Shell, useMe } from "@/components/ui";
import PhotoView from "@/components/PhotoView";

const VERDICTS: Verdict[] = ["existing", "possibly_new", "uncertain"];

export default function ComparisonPage() {
  const { id } = useParams<{ id: string }>();
  const comparison = useLoad<Comparison>(`/comparisons/${id}`);
  const c = comparison.data;
  const pickup = useLoad<Inspection>(c ? `/inspections/${c.pickup_id}` : null);
  const ret = useLoad<Inspection>(c ? `/inspections/${c.return_id}` : null);
  const action = useAction();
  const currency = useMe()?.currency;

  if (!c || !pickup.data || !ret.data) {
    return <Shell><Loading error={comparison.error || pickup.error || ret.error}
                           retry={() => { comparison.reload(); pickup.reload(); ret.reload(); }} /></Shell>;
  }
  const found = ret.data.photos.flatMap((p) => p.findings);
  const costs = c.items.filter((i) => i.verdict === "possibly_new")
    .flatMap((i) => found.find((f) => f.id === i.return_finding_id)?.repair_cost ?? []);
  const count = (v: Verdict) => c.items.filter((i) => i.verdict === v).length;

  return (
    <Shell back={{ href: `/inspections/${c.return_id}`, text: "Return inspection" }}>
      <h1>Pickup and return</h1>
      <MockBanner show={ret.data.photos.some((p) => p.mock)} />
      <p>{count("possibly_new")} possibly new, {count("uncertain")} uncertain, {count("existing")} existing. Check each one yourself.</p>
      {costs.length > 0 && <p><strong>Repair cost of possibly new damage: {money(costs.reduce((a, b) => a + b, 0), currency)}</strong></p>}
      <Alert>{action.error}</Alert>
      {c.items.length === 0 && <p className="muted">No damage was recorded at pickup or return.</p>}
      {ANGLES.map((angle) => {
        const items = c.items.filter((i) => i.angle === angle);
        if (!items.length) return null;
        const before = pickup.data!.photos.find((p) => p.angle === angle);
        const after = ret.data!.photos.find((p) => p.angle === angle);
        // Both photos use the item's number, so matching outlines can be found by eye.
        const numbered = (photo: typeof before, key: "pickup_finding_id" | "return_finding_id") =>
          items.flatMap((item, i) => {
            const f = photo?.findings.find((x) => x.id === item[key]);
            return f ? [{ ...f, n: i + 1 }] : [];
          });
        return (
          <section key={angle} className="grid gap-3">
            <h2>{label(angle)}</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <figure className="m-0"><figcaption>Pickup</figcaption>{before ? <PhotoView photo={before} findings={numbered(before, "pickup_finding_id")} /> : <p className="muted">No photo of this area.</p>}</figure>
              <figure className="m-0"><figcaption>Return</figcaption>{after ? <PhotoView photo={after} findings={numbered(after, "return_finding_id")} /> : <p className="muted">No photo of this area.</p>}</figure>
            </div>
            <ul className="ruled">
              {items.map((item, i) => {
                const atReturn = after?.findings.find((x) => x.id === item.return_finding_id);
                const f = atReturn ?? before?.findings.find((x) => x.id === item.pickup_finding_id);
                return (
                  <li key={item.id} className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <strong>{i + 1}. {label(f?.damage_type ?? "damage")}</strong>
                      <p className="muted">{item.decided_by ? "Decided by an inspector." : item.reason}</p>
                      {atReturn && item.verdict !== "existing" && (
                        <Assess finding={atReturn} name={`${label(angle)} item ${i + 1}`} reload={ret.reload} />
                      )}
                    </div>
                    <select className="control !w-auto" aria-label={`Verdict for ${angle} item ${i + 1}`}
                            value={item.verdict} disabled={action.busy}
                            onChange={(e) => action.run(async () => {
                              await api(`/comparison-items/${item.id}`, "PATCH", { verdict: e.target.value });
                              await comparison.reload();
                            })}>
                      {VERDICTS.map((v) => <option key={v} value={v}>{label(v)}</option>)}
                    </select>
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </Shell>
  );
}
