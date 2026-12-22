"use client";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ANGLES, DAMAGE_TYPES, SIDES, api, label, type Comparison, type Inspection, type Point } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { Alert, Loading, MockBanner, Shell, canManage, useMe } from "@/components/ui";
import PhotoView from "@/components/PhotoView";
import Assess from "@/components/Assess";
import { HandoverFacts, HandoverForm, Signature } from "@/components/Handover";

function Review() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const wanted = useSearchParams().get("angle");
  const { data, error, reload } = useLoad<Inspection>(`/inspections/${id}`);
  const action = useAction();
  const me = useMe();
  const [raised, setRaised] = useState(false);
  const [selected, setSelected] = useState<string>();
  const [drawing, setDrawing] = useState<{ finding?: string; points: Point[] }>();
  const [newType, setNewType] = useState(DAMAGE_TYPES[0]);

  const waiting = data?.photos.some((p) => p.detection_status === "queued");
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(reload, 1500);
    return () => clearInterval(timer);
  }, [waiting, reload]);

  if (!data) return <Shell><Loading error={error} retry={reload} /></Shell>;

  const photo = data.photos.find((p) => p.angle === wanted) ?? data.photos[0];
  const open = data.status === "draft";
  const findings = photo?.findings.map((f, i) => ({ ...f, n: i + 1 })) ?? [];
  const pending = data.photos.flatMap((p) => p.findings).filter((f) => f.review_status === "pending").length;
  const blocker = SIDES.some((s) => !data.photos.some((p) => p.angle === s)) ? "Take all four sides first."
    : waiting ? "Detection is still running."
    : data.photos.some((p) => p.detection_status === "failed") ? "Retry the failed detection first."
    : pending ? `${pending} finding${pending > 1 ? "s" : ""} left to review.` : "";

  const change = (path: string, method: string, body?: object) =>
    action.run(async () => { await api(path, method, body); await reload(); });

  const saveDrawing = () => action.run(async () => {
    if (!drawing || !photo) return;
    if (drawing.finding) await api(`/findings/${drawing.finding}`, "PATCH", { polygon: drawing.points });
    else await api(`/photos/${photo.id}/findings`, "POST", { damage_type: newType, polygon: drawing.points });
    setDrawing(undefined);
    await reload();
  });

  const compare = () => action.run(async () => {
    const made = await api<Comparison>(`/inspections/${id}/comparison`, "POST");
    router.push(`/comparisons/${made.id}`);
  });

  const dispute = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    action.run(async () => {
      await api(`/inspections/${id}/disputes`, "POST", Object.fromEntries(new FormData(form)));
      form.reset();
      setRaised(true);
    });
  };
  const remove = () => action.run(async () => {
    await api(`/inspections/${id}`, "DELETE");
    router.push(`/vehicles/${data.vehicle_id}`);
  });

  return (
    <Shell back={{ href: `/vehicles/${data.vehicle_id}`, text: "Vehicle" }}>
      <h1>{label(data.kind)} {open ? "review" : "inspection"}</h1>
      <MockBanner show={data.photos.some((p) => p.mock)} />
      {open && data.photos.some((p) => p.by_hand) && (
        <p className="muted">No damage model is installed. Mark damage yourself with <strong>Add damage</strong>.</p>
      )}
      {!photo ? (
        <p className="muted">No photos yet. <Link href={`/inspections/${id}/capture`}>Take photos</Link></p>
      ) : (
        <>
          <div className="grid grid-cols-4 gap-2" role="group" aria-label="Vehicle side">
            {ANGLES.filter((a) => SIDES.includes(a) || data.photos.some((x) => x.angle === a)).map((a) => {
              const p = data.photos.find((x) => x.angle === a);
              return (
                <button key={a} className="btn !px-1 !whitespace-normal" aria-pressed={a === photo.angle} disabled={!p}
                        onClick={() => { setDrawing(undefined); router.replace(`?angle=${a}`, { scroll: false }); }}>
                  {label(a)}
                </button>
              );
            })}
          </div>
          <PhotoView photo={photo} findings={findings} selected={selected} points={drawing?.points}
                     onPoint={drawing && ((p) => setDrawing((d) => d && { ...d, points: [...d.points, p] }))} />
          {drawing && (
            <div className="entry flex flex-wrap items-center gap-2">
              <p className="w-full">Tap around the damage. {drawing.points.length} of at least 3 points.</p>
              <button className="btn btn--primary" disabled={drawing.points.length < 3 || action.busy} onClick={saveDrawing}>Save outline</button>
              <button className="btn" disabled={!drawing.points.length}
                      onClick={() => setDrawing({ ...drawing, points: drawing.points.slice(0, -1) })}>Undo point</button>
              <button className="btn" onClick={() => setDrawing(undefined)}>Cancel</button>
            </div>
          )}
          <Alert>{action.error || error}</Alert>
          {photo.detection_status === "queued" && <p role="status">Looking for damage in this photo.</p>}
          {photo.detection_status === "failed" && (
            <div className="alert">
              <p>{photo.detection_error}</p>
              <button className="btn mt-2" onClick={() => change(`/photos/${photo.id}/detect`, "POST")}>Retry detection</button>
            </div>
          )}
          {photo.detection_status === "done" && findings.length === 0 && (
            <p className="muted">No damage recorded on this side. Add any you can see.</p>
          )}
          <ul className="ruled">
            {findings.map((f) => (
              <li key={f.id} className="grid gap-2" onFocus={() => setSelected(f.id)} onPointerEnter={() => setSelected(f.id)}>
                <div className="flex flex-wrap items-center gap-2">
                  <strong>{f.n}. {label(f.damage_type)}</strong>
                  <span className="muted">
                    {f.source === "manual" ? "Added by hand" : `${Math.round((f.confidence ?? 0) * 100)}% confidence`}
                  </span>
                  <span className={`chip ${f.review_status === "pending" ? "chip--warn" : "chip--good"}`}>
                    {f.review_status === "pending" ? "Needs review" : label(f.review_status)}
                  </span>
                </div>
                {open && (
                  <div className="flex flex-wrap gap-2">
                    {f.review_status === "pending" && (
                      <button className="btn btn--primary" disabled={action.busy}
                              onClick={() => change(`/findings/${f.id}`, "PATCH", {})}>Accept</button>
                    )}
                    <select className="control !w-auto" aria-label={`Damage type of finding ${f.n}`} value={f.damage_type}
                            disabled={action.busy}
                            onChange={(e) => change(`/findings/${f.id}`, "PATCH", { damage_type: e.target.value })}>
                      {DAMAGE_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}
                    </select>
                    <button className="btn" onClick={() => setDrawing({ finding: f.id, points: [] })}>Redraw</button>
                    <button className="btn" disabled={action.busy}
                            onClick={() => confirm(`Delete finding ${f.n}?`) && change(`/findings/${f.id}`, "DELETE")}>Delete</button>
                  </div>
                )}
                {f.review_status !== "pending" && <Assess finding={f} name={`finding ${f.n}`} reload={reload} />}
              </li>
            ))}
          </ul>
          {open && !drawing && (
            <div className="flex flex-wrap gap-2">
              <select className="control !w-auto" aria-label="Type of damage to add" value={newType}
                      onChange={(e) => setNewType(e.target.value)}>
                {DAMAGE_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}
              </select>
              <button className="btn" onClick={() => setDrawing({ points: [] })}>Add damage</button>
              <Link className="btn" href={`/inspections/${id}/capture`}>Retake or add photos</Link>
            </div>
          )}
        </>
      )}
      <h2>Handover details</h2>
      {open ? <HandoverForm data={data} reload={reload} /> : (
        <>
          <HandoverFacts data={data} />
          <h2>Customer signature</h2>
          <Signature data={data} reload={reload} />
        </>
      )}
      {open ? (
        <>
          <p className="muted">Save the handover details before completing.</p>
          {blocker && <p className="muted">{blocker}</p>}
          <button className="btn btn--primary" disabled={!!blocker || action.busy}
                  onClick={() => confirm("Complete this inspection? It cannot be changed afterwards.")
                    && change(`/inspections/${id}/complete`, "POST")}>
            Complete inspection
          </button>
        </>
      ) : (
        <div className="flex flex-wrap gap-2">
          {data.kind === "return" && (
            <button className="btn btn--primary" disabled={action.busy} onClick={compare}>Compare with pickup</button>
          )}
          <Link className="btn" href={`/inspections/${id}/report`}>Report</Link>
        </div>
      )}
      {!open && (
        <details className="entry">
          <summary>Raise a dispute</summary>
          <form onSubmit={dispute} className="mt-3 grid gap-2">
            <label className="field">What is disputed?<textarea name="reason" required maxLength={2000} /></label>
            <button className="btn" disabled={action.busy}>Raise dispute</button>
            {raised && <p role="status">Dispute raised. <Link href="/disputes">View disputes</Link></p>}
          </form>
        </details>
      )}
      {canManage(me) && (
        <button className="btn justify-self-start" disabled={action.busy}
                onClick={() => confirm("Delete this inspection and its photos? This cannot be undone.") && remove()}>
          Delete inspection
        </button>
      )}
    </Shell>
  );
}

export default function Page() {
  return <Suspense><Review /></Suspense>;
}
