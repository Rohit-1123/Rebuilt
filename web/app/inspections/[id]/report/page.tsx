"use client";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api, label, type Inspection, type Photo, type Point, type Redaction } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { Alert, Loading, Shell } from "@/components/ui";
import PhotoView from "@/components/PhotoView";

function Blur({ photo, saved }: { photo: Photo; saved: () => Promise<void> }) {
  const [boxes, setBoxes] = useState<Redaction[]>(photo.redactions);
  const [kind, setKind] = useState<Redaction["kind"]>("plate");
  const [corner, setCorner] = useState<Point>();
  const [editing, setEditing] = useState(!photo.redaction_confirmed_at);
  const action = useAction();

  const tap = ([x, y]: Point) => {
    if (!corner) return setCorner([x, y]);
    const [a, b] = corner;
    if (Math.abs(x - a) < 0.01 || Math.abs(y - b) < 0.01) return; // a double tap would cover nothing
    setBoxes([...boxes, { kind, box: [Math.min(a, x), Math.min(b, y), Math.abs(x - a), Math.abs(y - b)] }]);
    setCorner(undefined);
  };
  const confirmBoxes = () => action.run(async () => {
    await api(`/photos/${photo.id}/redactions`, "PUT", { redactions: boxes });
    await saved();
    setEditing(false);
  });

  return (
    <section className="grid gap-2">
      <div className="flex items-center justify-between gap-2">
        <h2>{label(photo.angle)}</h2>
        <span className={`chip ${editing ? "chip--warn" : "chip--good"}`}>{editing ? "Needs check" : "Checked"}</span>
      </div>
      <PhotoView photo={photo} boxes={boxes} points={corner ? [corner] : []} onPoint={editing ? tap : undefined} />
      {editing ? (
        <>
          <p className="muted">To cover a face or plate, tap one corner, then the opposite corner.</p>
          <div className="flex flex-wrap gap-2">
            <select className="control !w-auto" aria-label="What the next box covers" value={kind}
                    onChange={(e) => setKind(e.target.value as Redaction["kind"])}>
              <option value="plate">Number plate</option>
              <option value="face">Face</option>
            </select>
            <button className="btn" disabled={!boxes.length && !corner}
                    onClick={() => { if (corner) setCorner(undefined); else setBoxes(boxes.slice(0, -1)); }}>Undo</button>
            <button className="btn btn--primary" disabled={action.busy || !!corner} onClick={confirmBoxes}>
              {boxes.length ? "Confirm all are covered" : "Confirm nothing to cover"}
            </button>
          </div>
        </>
      ) : (
        <button className="btn" onClick={() => setEditing(true)}>Change boxes</button>
      )}
      <Alert>{action.error}</Alert>
    </section>
  );
}

export default function ReportPage() {
  const { id } = useParams<{ id: string }>();
  const { data, error, reload } = useLoad<Inspection>(`/inspections/${id}`);
  const action = useAction();
  const [report, setReport] = useState<string>();

  if (!data) return <Shell><Loading error={error} retry={reload} /></Shell>;
  const unchecked = data.photos.filter((p) => !p.redaction_confirmed_at).length;

  return (
    <Shell back={{ href: `/inspections/${id}`, text: "Inspection" }}>
      <h1>Report</h1>
      {data.status !== "completed" ? <p>Complete the inspection before making a report.</p> : (
        <>
          <p>Check every photo. Faces and number plates inside your boxes are blurred in the PDF.</p>
          {data.photos.map((p) => (
            <Blur key={p.id} photo={p} saved={async () => { setReport(undefined); await reload(); }} />
          ))}
          {unchecked > 0 && <p className="muted">{unchecked} photo{unchecked > 1 ? "s" : ""} left to check.</p>}
          <button className="btn btn--primary" disabled={unchecked > 0 || action.busy}
                  onClick={() => action.run(async () => {
                    setReport((await api<{ id: string }>(`/inspections/${id}/report`, "POST")).id);
                  })}>
            {action.busy ? "Making the PDF" : "Make PDF report"}
          </button>
          <Alert>{action.error}</Alert>
          {report && <a className="btn" href={`/api/v1/reports/${report}`} download>Download report</a>}
        </>
      )}
    </Shell>
  );
}
