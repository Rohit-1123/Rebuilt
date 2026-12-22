"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type Billing } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { installPrompt } from "@/components/CatchInstall";
import { Alert, Shell, canManage, useMe } from "@/components/ui";

export default function More() {
  const me = useMe();
  const billing = useLoad<Billing>("/billing").data;
  const [installed, setInstalled] = useState(true);
  const [help, setHelp] = useState(false);
  const backup = useAction();
  const [made, setMade] = useState<{ path: string; size: number }>();
  useEffect(() => setInstalled(matchMedia("(display-mode: standalone)").matches), []);

  const links = [
    ...(canManage(me) ? [["/team", "Team"], ["/audit", "Audit log"]] : []),
    ...(billing && billing.mode !== "off" ? [["/billing", "Plan"]] : []), ["/account", "Account"],
  ];
  const signOut = async () => {
    await api("/auth/logout", "POST").catch(() => {});
    location.assign("/login");
  };

  return (
    <Shell>
      <h1>More</h1>
      <ul className="ruled rows">
        {links.map(([href, text]) => <li key={href}><Link href={href}>{text}</Link></li>)}
      </ul>
      {!installed && (
        <button className="btn btn--primary" onClick={() => (installPrompt ? installPrompt.prompt() : setHelp(true))}>
          Install app
        </button>
      )}
      {help && !installed && (
        <p role="status">
          Open your browser menu and choose <strong>Install app</strong> or <strong>Add to Home screen</strong>.
          On iPhone, use the Share button in Safari.
        </p>
      )}
      {me?.local && me.role === "owner" && (
        <section className="entry grid gap-2">
          <h2>Backup</h2>
          <p>Saves the database and every photo from all accounts on this PC into one file. The file is not encrypted.
            Copy it to a USB drive or another PC: backups on this PC are removed after 14 days.</p>
          <button className="btn" disabled={backup.busy}
                  onClick={() => { setMade(undefined); backup.run(async () => setMade(await api("/backup", "POST"))); }}>
            {backup.busy ? "Making the backup" : "Make a backup"}
          </button>
          <Alert>{backup.error}</Alert>
          {made && <p role="status" className="break-all">Saved {(made.size / 1048576).toFixed(1)} MB to {made.path}</p>}
        </section>
      )}
      <p className="muted">Version {process.env.NEXT_PUBLIC_VERSION}</p>
      <button className="btn" onClick={signOut}>Sign out</button>
    </Shell>
  );
}
