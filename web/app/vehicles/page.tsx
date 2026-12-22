"use client";
import Link from "next/link";
import { useState } from "react";
import { api, type Vehicle } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { Alert, Loading, Shell, Thumb } from "@/components/ui";

export default function Vehicles() {
  const { data, error, reload } = useLoad<Vehicle[]>("/vehicles");
  const [adding, setAdding] = useState(false);
  const action = useAction();
  const [query, setQuery] = useState("");
  // Every word must appear somewhere; spaces and dashes in a plate do not matter.
  const squash = (s: string) => s.toLowerCase().replace(/[\s-]/g, "");
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const found = data?.filter((v) => {
    const text = `${v.plate} ${v.make} ${v.model} ${v.year ?? ""}`.toLowerCase();
    return words.every((w) => text.includes(w)) || squash(v.plate).includes(squash(query));
  }) ?? [];

  const add = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const { year, ...rest } = Object.fromEntries(new FormData(e.currentTarget));
    action.run(async () => {
      await api("/vehicles", "POST", { ...rest, year: year ? Number(year) : null });
      setAdding(false);
      await reload();
    });
  };

  return (
    <Shell>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1>Vehicles</h1>
        <button className="btn" aria-expanded={adding} onClick={() => setAdding(!adding)}>
          {adding ? "Cancel" : "Add vehicle"}
        </button>
      </div>
      {adding && (
        <form onSubmit={add} className="entry grid gap-3 sm:grid-cols-2">
          <label className="field">Number plate<input name="plate" required maxLength={80} /></label>
          <label className="field">Make<input name="make" required maxLength={80} /></label>
          <label className="field">Model<input name="model" required maxLength={80} /></label>
          <label className="field">Year (optional)<input name="year" type="number" min={1900} max={2100} /></label>
          <Alert>{action.error}</Alert>
          <button className="btn btn--primary sm:col-span-2" disabled={action.busy}>Save vehicle</button>
        </form>
      )}
      {!data ? <Loading error={error} retry={reload} /> : data.length === 0 ? (
        <p className="muted">No vehicles yet. Add one to start an inspection.</p>
      ) : (<>
        <label className="field">Search by plate, make or model
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
        <p className="muted" role="status">{query && (found.length ? `${found.length} found` : "No vehicle matches that search.")}</p>
        <ul className="ruled">
          {found.map((v) => (
            <li key={v.id}>
              <Link href={`/vehicles/${v.id}`} className="flex items-center gap-3 py-2 no-underline">
                <Thumb id={v.photo_id} />
                <span className="font-medium">{v.make} {v.model} {v.year}</span>
                <span className="plate ml-auto">{v.plate}</span>
              </Link>
            </li>
          ))}
        </ul>
      </>)}
    </Shell>
  );
}
