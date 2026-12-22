"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ANGLES, EXTRAS, SIDES, ApiError, api, label, type Angle, type Inspection } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { Alert, Loading, Shell, useMe } from "@/components/ui";
import PhotoView from "@/components/PhotoView";

const TIPS: Record<Angle, string> = {
  front: "Stand facing the front, far enough to fit the whole bumper and both mirrors.",
  back: "Stand facing the back and fit the whole bumper and both lamps.",
  left: "Stand square to the left side and fit both wheels.",
  right: "Stand square to the right side and fit both wheels.",
};

type Link = { url: string; minutes: number; qr_size: number; qr_path: string };

/** Pairs a phone on the same Wi-Fi with this inspection. Only offered when the app runs on this PC. */
function UsePhone({ id, reload }: { id: string; reload: () => Promise<void> }) {
  const [link, setLink] = useState<Link>();
  const action = useAction();
  useEffect(() => {
    if (!link) return;
    const poll = setInterval(reload, 3000);
    const end = setTimeout(() => setLink(undefined), link.minutes * 60_000);
    return () => { clearInterval(poll); clearTimeout(end); };
  }, [link, reload]);
  if (!link) return (
    <>
      <button className="btn" disabled={action.busy}
              onClick={() => action.run(async () => setLink(await api<Link>(`/inspections/${id}/phone`, "POST")))}>
        Use my phone&apos;s camera
      </button>
      <Alert>{action.error}</Alert>
    </>
  );
  const size = link.qr_size + 8; // the white margin scanners need
  return (
    <div className="entry grid gap-3">
      <p>Scan this with your phone&apos;s camera. The phone must be on the same Wi-Fi as this PC. Photos appear here as you take them.</p>
      <svg className="qr" viewBox={`-4 -4 ${size} ${size}`} role="img" aria-label="QR code for the phone">
        <rect x={-4} y={-4} width={size} height={size} fill="#fff" /><path d={link.qr_path} fill="#000" />
      </svg>
      <p className="muted break-all">Or type this address: {link.url}</p>
      <p className="muted">If Windows asks about network access, allow it on private networks. The link works for {link.minutes} minutes
        and can only add photos to this inspection. Photos travel unencrypted, so use a Wi-Fi network you trust.</p>
      <button className="btn" onClick={() => { api(`/inspections/${id}/phone`, "DELETE").catch(() => {}); setLink(undefined); }}>
        Stop using the phone
      </button>
    </div>
  );
}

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
  const local = useMe()?.local;
  const removal = useAction();
  const [rejected, setRejected] = useState<{ file: File; message: string; problems: string[] }>();

  if (!data) return <Shell><Loading error={error} retry={reload} /></Shell>;
  const taken = new Map(data.photos.map((p) => [p.angle, p]));
  const missing = SIDES.filter((a) => !taken.has(a));
  const angle = chosen ?? missing[0] ?? "front";
  const extra = !SIDES.includes(angle);
  const nextCloseUp = EXTRAS.find((a) => a.startsWith("close_up") && !taken.has(a));
  const name = label(angle).toLowerCase();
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
            {ANGLES.filter((a) => SIDES.includes(a) || taken.has(a)).map((a) => (
              <button key={a} className="btn !px-1 !whitespace-normal" aria-pressed={a === angle} disabled={busy}
                      onClick={() => { setChosen(a); setRejected(undefined); }}>
                {label(a)}{taken.has(a) && <span className="visually-hidden">, taken</span>}
              </button>
            ))}
          </div>
          <p className="muted">{4 - missing.length} of 4 sides taken</p>
          {photo ? <PhotoView photo={photo} /> : !extra && <div className="entry"><Guide angle={angle} /></div>}
          {extra && <h2>{label(angle)}</h2>}
          <p>{TIPS[angle] ?? "Fill the photo with this area and hold still. For a comparison, take the same view at pickup and return."}</p>
          {rejected && (
            <div className="alert" role="alert">
              <p className="font-medium">{rejected.message}</p>
              {rejected.problems.map((p) => <p key={p}>{p}</p>)}
              {rejected.problems.length > 0 && (
                <button className="btn mt-2" onClick={() => upload(rejected.file, true)}>Use this photo anyway</button>
              )}
            </div>
          )}
          <label className={`btn ${missing.length || (extra && !photo) ? "btn--primary" : ""}`} aria-disabled={busy}>
            {busy ? "Uploading" : photo ? `Retake ${name} photo` : `Take ${name} photo`}
            <input type="file" accept="image/*" capture="environment" className="visually-hidden" disabled={busy}
                   onChange={(e) => { const f = e.target.files?.[0]; e.target.value = "";
                     if (f && (!reviewed || confirm("Retaking removes the findings you reviewed on this photo. Continue?"))) upload(f); }} />
          </label>
          {extra && photo && (
            <button className="btn" disabled={removal.busy}
                    onClick={() => confirm("Remove this photo and any damage marked on it?") && removal.run(async () => {
                      await api(`/inspections/${id}/photos/${angle}`, "DELETE");
                      await reload();
                      setChosen(undefined);
                    })}>Remove this photo</button>
          )}
          <label className="field">Add an extra photo (optional)
            <select value="" disabled={busy} onChange={(e) => { setChosen(e.target.value); setRejected(undefined); }}>
              <option value="" disabled>Choose an area</option>
              {nextCloseUp && <option value={nextCloseUp}>Close-up of damage</option>}
              {EXTRAS.filter((a) => !a.startsWith("close_up") && !taken.has(a)).map((a) => <option key={a} value={a}>{label(a)}</option>)}
            </select>
          </label>
          {local && <UsePhone id={id} reload={reload} />}
          <Alert>{error || removal.error}</Alert>
          {missing.length === 0 && <Link className="btn btn--primary" href={`/inspections/${id}`}>Review findings</Link>}
        </>
      )}
    </Shell>
  );
}
