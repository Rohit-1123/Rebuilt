"use client";
import { useEffect, useState } from "react";
import { useMe } from "@/components/ui";

const REPO = "Rohit-1123/Rebuilt";
const DAY = 86_400_000;
const KEY = "rebuilt-update";

const newer = (a: string, b: string) => {
  const [x, y] = [a, b].map((v) => v.split(".").map(Number));
  const i = [0, 1, 2].find((n) => x[n] !== y[n]);
  return i !== undefined && x[i] > y[i];
};

/** Asks GitHub at most once a day, and only on a PC the person can update themselves. */
export default function UpdateNotice() {
  const local = useMe()?.local;
  const [latest, setLatest] = useState("");
  useEffect(() => {
    if (!local) return;
    (async () => {
      try {
        let seen = JSON.parse(localStorage.getItem(KEY) ?? "null") as { at: number; version: string } | null;
        if (!seen || Date.now() - seen.at > DAY) {
          // Not /releases/latest: that skips pre-releases.
          const [release] = await (await fetch(`https://api.github.com/repos/${REPO}/releases?per_page=1`)).json();
          seen = { at: Date.now(), version: String(release.tag_name).replace(/^v/, "") };
          localStorage.setItem(KEY, JSON.stringify(seen));
        }
        if (/^\d+\.\d+\.\d+$/.test(seen.version)) setLatest(seen.version);
      } catch { /* offline: say nothing */ }
    })();
  }, [local]);
  if (!latest || !newer(latest, process.env.NEXT_PUBLIC_VERSION!)) return null;
  return (
    <p className="mock" role="status">
      Rebuilt {latest} is available. You have {process.env.NEXT_PUBLIC_VERSION}.{" "}
      <a href={`https://github.com/${REPO}/releases`} target="_blank" rel="noreferrer">Get the update</a>
    </p>
  );
}
