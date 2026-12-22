"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ANGLES, ApiError, api, label, type Angle, type Inspection } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";
import { Alert, Loading, Shell } from "@/components/ui";
import PhotoView from "@/components/PhotoView";

const TIPS: Record<Angle, string> = {
  front: "Stand facing the front, far enough to fit the whole bumper and both mirrors.",
  back: "Stand facing the back and fit the whole bumper and both lamps.",
  left: "Stand square to the left side and fit both wheels.",
  right: "Stand square to the right side and fit both wheels.",
};

function Guide({ angle }: { angle: Angle }) {
  const side = angle === "left" || angle === "right";
  return (
    <svg viewBox="0 0 200 110" className="mx-auto w-full max-w-72" role="img" aria-label={`Framing guide: ${angle}`}>
      <g className="guide" transform={angle === "right" ? "translate(200 0) scale(-1 1)" : undefined}>
        {side ? (
          <><path d="M12 80 V60 Q20 52 45 50 L70 28 H135 L160 50 Q188 54 190 66 V80 Z" />
            <circle cx="50" cy="82" r="14" /><circle cx="152" cy="82" r="14" /></>
        ) : (
          <><path d="M45 85 V55 L62 25 H138 L155 55 V85 Z M45 55 H155" />
            <path d="M50 85 V98 H68 V85 M132 85 V98 H150 V85" />
            <circle cx="62" cy="70" r="6" /><circle cx="138" cy="70" r="6" /></>
        )}
      </g>
    </svg>
  );
}

export default function Capture() {
  const { id } = useParams<{ id: string }>();
  const { data, error, reload } = useLoad<Inspection>(`/inspections/${id}`);
  const [chosen, setChosen] = useState<Angle>();
  const [busy, setBusy] = useState(false);
  const [rejected, setRejected] = useState<{ file: File; message: string; problems: string[] }>();

  if (!data) return <Shell><Loading error={error} retry={reload} /></Shell>;
  const taken = new Map(data.photos.map((p) => [p.angle, p]));
  const angle = chosen ?? ANGLES.find((a) => !taken.has(a)) ?? "front";
  const photo = taken.get(angle);

  const upload = async (file: File, force = false) => {
    // The API refuses these, but the proxy in front of it fails first with no useful message.
    if (file.size > 15 * 1024 * 1024) return setRejected({ file, message: "The photo is larger than 15 MB.", problems: [] });
    setBusy(true);
    setRejected(undefined);
    const form = new FormData();
    form.append("file", file);
    try {
      await api(`/inspections/${id}/photos/${angle}?force=${force}`, "PUT", form);
      await reload();
      setChosen(undefined); // move to the next missing angle
    } catch (e) {
      const problems = (e as ApiError).problems ?? [];
      setRejected({ file, message: (e as Error).message, problems });
    } finally {
      setBusy(false);
    }
  };

  const reviewed = photo?.findings.some((f) => f.review_status !== "pending");

  return (
    <Shell back={{ href: `/vehicles/${data.vehicle_id}`, text: "Vehicle" }}>
      <h1>{label(data.kind)} photos</h1>
      {data.status !== "draft" ? (
        <p>This inspection is completed. <Link href={`/inspections/${id}`}>View it</Link></p>
      ) : (
        <>
          <div className="grid grid-cols-4 gap-2" role="group" aria-label="Vehicle side">
            {ANGLES.map((a) => (
              <button key={a} className="btn !px-1" aria-pressed={a === angle} disabled={busy}
                      onClick={() => { setChosen(a); setRejected(undefined); }}>
                {label(a)}{taken.has(a) && <span className="visually-hidden">, taken</span>}
              </button>
            ))}
          </div>
          <p className="muted">{taken.size} of 4 taken</p>
          {photo ? <PhotoView photo={photo} /> : <div className="entry"><Guide angle={angle} /></div>}
          <p>{TIPS[angle]}</p>
          {rejected && (
            <div className="alert" role="alert">
              <p className="font-medium">{rejected.message}</p>
              {rejected.problems.map((p) => <p key={p}>{p}</p>)}
              {rejected.problems.length > 0 && (
                <button className="btn mt-2" onClick={() => upload(rejected.file, true)}>Use this photo anyway</button>
              )}
            </div>
          )}
          <label className={`btn ${taken.size < 4 ? "btn--primary" : ""}`} aria-disabled={busy}>
            {busy ? "Uploading" : photo ? `Retake ${angle} photo` : `Take ${angle} photo`}
            <input type="file" accept="image/*" capture="environment" className="visually-hidden" disabled={busy}
                   onChange={(e) => { const f = e.target.files?.[0]; e.target.value = "";
                     if (f && (!reviewed || confirm("Retaking removes the findings you reviewed on this photo. Continue?"))) upload(f); }} />
          </label>
          <Alert>{error}</Alert>
          {taken.size === 4 && <Link className="btn btn--primary" href={`/inspections/${id}`}>Review findings</Link>}
        </>
      )}
    </Shell>
  );
}
