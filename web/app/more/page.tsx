"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type Billing } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";
import { installPrompt } from "@/components/CatchInstall";
import { Shell, canManage, useMe } from "@/components/ui";

export default function More() {
  const me = useMe();
  const billing = useLoad<Billing>("/billing").data;
  const [installed, setInstalled] = useState(true);
  const [help, setHelp] = useState(false);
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
      <button className="btn" onClick={signOut}>Sign out</button>
    </Shell>
  );
}
