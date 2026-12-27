import type { Metadata } from "next";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = { title: "No such page · IPO Setu" };

export default function NotFound() {
  return (
    <AppShell current="" crumb={<b>No such page</b>}>
      <div className="sh-head"><div>
        <h1>There is no page at this address</h1>
        <p>It may have been mistyped, or the page has moved. Your draft and your files are not affected.</p>
      </div></div>
      <div className="btnrow"><Link className="btn btn-primary btn-md" href="/dashboard">Go to the overview</Link></div>
    </AppShell>
  );
}
