"use client";
import Link from "next/link";
import { label, when, type Dashboard } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";
import UpdateNotice from "@/components/UpdateNotice";
import { Loading, Shell, Thumb } from "@/components/ui";

export default function DashboardPage() {
  const { data, error, reload } = useLoad<Dashboard>("/dashboard");
  return (
    <Shell>
      <h1>Dashboard</h1>
      <UpdateNotice />
      {!data ? <Loading error={error} retry={reload} /> : (
        <>
          <dl className="m-0 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {([["Vehicles", data.vehicles], ["Inspections in progress", data.drafts],
               ["Inspections completed", data.completed], ["Open disputes", data.open_disputes]] as const).map(([name, n]) => (
              <div key={name} className="entry"><dt className="muted">{name}</dt><dd className="num m-0 text-2xl">{n}</dd></div>
            ))}
          </dl>
          {data.limits && <p className="muted">
            This plan: {data.usage.vehicles} of {data.limits.vehicles} vehicles, {data.usage.inspections_per_month} of{" "}
            {data.limits.inspections_per_month} inspections this month, {data.usage.members} of {data.limits.members} members.
          </p>}
          <h2>Recent inspections</h2>
          {data.recent.length === 0 ? (
            <p className="muted">No inspections yet. <Link href="/vehicles">Choose a vehicle</Link> to start one.</p>
          ) : (
            <ul className="ruled">
              {data.recent.map((i) => (
                <li key={i.id} className="flex flex-wrap items-center gap-3">
                  <Thumb id={i.photo_id} />
                  <Link href={`/inspections/${i.id}`}>{label(i.kind)}: {i.make} {i.model}, <span className="plate">{i.plate}</span></Link>
                  <span className="muted ml-auto">{when(i.created_at)}, {i.status === "completed" ? "completed" : "in progress"}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Shell>
  );
}
