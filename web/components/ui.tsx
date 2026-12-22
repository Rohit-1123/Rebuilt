"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api, type Me } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export const useMe = () => useLoad<Me>("/auth/me").data;
export const canManage = (me?: Me) => me?.role === "owner" || me?.role === "manager";

const ICONS = {
  home: "M3 11 12 3l9 8M5 10v10h14V10",
  car: "M3 17v-5l3-6h12l3 6v5zM3 12h18M6 17v2M18 17v2",
  flag: "M5 21V4h13l-2 4 2 4H5",
  more: "M4 6h16M4 12h16M4 18h16",
};
const TABS = [
  { href: "/dashboard", text: "Home", icon: "home", also: [] },
  { href: "/vehicles", text: "Vehicles", icon: "car", also: ["/inspections", "/comparisons"] },
  { href: "/disputes", text: "Disputes", icon: "flag", also: [] },
  { href: "/more", text: "More", icon: "more", also: ["/team", "/audit", "/billing", "/account"] },
] as const;

export function Shell({ back, children }: { back?: { href: string; text: string }; children: React.ReactNode }) {
  const me = useMe();
  const path = usePathname();
  const here = (tab: (typeof TABS)[number]) => [tab.href, ...tab.also].some((p) => path.startsWith(p));
  return (
    <div className="app">
      <header className="bar">
        {back ? <Link href={back.href} className="back">
          <svg viewBox="0 0 24 24" className="icon" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>{back.text}
        </Link> : <span className="font-medium">{me?.organisation ?? "Rebuilt"}</span>}
      </header>
      <nav className="tabs">
        {TABS.map((tab) => (
          <Link key={tab.href} href={tab.href} aria-current={here(tab) ? "page" : undefined}>
            <svg viewBox="0 0 24 24" className="icon" aria-hidden="true"><path d={ICONS[tab.icon]} /></svg>
            {tab.text}
          </Link>
        ))}
      </nav>
      <main className="page">{children}</main>
    </div>
  );
}

export const Alert = ({ children }: { children: React.ReactNode }) =>
  children ? <p role="alert" className="alert">{children}</p> : null;

export function Loading({ error, retry }: { error: string; retry: () => void }) {
  if (!error) return <div className="skeleton" role="status" aria-label="Loading" />;
  return (
    <div className="alert" role="alert">
      <p>{error}</p>
      <button className="btn mt-2" onClick={retry}>Try again</button>
    </div>
  );
}

export const MockBanner = ({ show }: { show: boolean }) =>
  show ? (
    <p className="mock">
      <strong>Mock detector.</strong> The outlines are invented test data. No real damage detection is running.
    </p>
  ) : null;

export const Thumb = ({ id }: { id: string | null }) =>
  id ? (
    // eslint-disable-next-line @next/next/no-img-element -- private image, served with the session cookie
    <img className="thumb" src={`/api/v1/photos/${id}/image`} alt="" loading="lazy" />
  ) : <span className="thumb" aria-hidden="true" />;
