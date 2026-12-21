"use client";
import type { Finding, Photo, Point, Redaction } from "@/lib/api";

type Props = {
  photo: Photo;
  findings?: (Finding & { n: number })[];
  selected?: string;
  boxes?: Redaction[];
  points?: Point[]; // outline or box being drawn
  onPoint?: (p: Point) => void; // set while drawing
};

export default function PhotoView({ photo, findings = [], selected, boxes = [], points = [], onPoint }: Props) {
  const tap = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!onPoint) return;
    const r = e.currentTarget.getBoundingClientRect();
    const clamp = (v: number) => Math.round(Math.min(1, Math.max(0, v)) * 10000) / 10000;
    onPoint([clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)]);
  };
  return (
    <div className={`photo ${onPoint ? "drawing" : ""}`} onPointerDown={tap}
         style={{ aspectRatio: `${photo.width} / ${photo.height}` }}>
      {/* eslint-disable-next-line @next/next/no-img-element -- private image, served with the session cookie */}
      <img src={`/api/v1/photos/${photo.id}/image`} alt={`${photo.angle} of the vehicle`} draggable={false} />
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true">
        {boxes.map(({ box: [x, y, w, h] }, i) => (
          <rect key={i} className="blurbox" x={x} y={y} width={w} height={h} />
        ))}
        {findings.map((f) => (
          <polygon key={f.id} className={`mark ${f.id === selected ? "mark--on" : ""}`}
                   points={f.polygon.join(" ")} />
        ))}
        {points.length > 1 && <polyline className="mark" points={points.join(" ")} />}
        {points.map(([x, y], i) => <ellipse key={i} className="vertex" cx={x} cy={y} rx={0.008} ry={0.011} />)}
      </svg>
      {findings.map((f) => (
        <span key={f.id} className="number" style={{ left: `${f.polygon[0][0] * 100}%`, top: `${f.polygon[0][1] * 100}%` }}>
          {f.n}
        </span>
      ))}
    </div>
  );
}
