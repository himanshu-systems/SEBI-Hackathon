"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, loadIssuer, AssetResult, AssetItem, AssetSource, ASSETS_ATTACHED_KEY } from "@/lib/api";
import { persistKV, restoreKV } from "@/lib/storage";
import { AppShell } from "@/components/AppShell";
import { FirstRun } from "@/components/Explain";
import { TilesSkeleton, RowsSkeleton } from "@/components/Loading";
import { Badge, Button, Empty, Skeleton, Tone } from "@/components/ui";
import "./assets.css";

/* ---------------------------------------------------------------------------
   Images. The useful question is not "which pictures does a DRHP need" but
   "who is supposed to produce each one" — measured from the three reference
   filings, most of them are not the company's to supply.

   The page is therefore grouped by source, not by chapter, and the two groups
   the company should NOT be asked for are stated first so nobody goes hunting
   for their banker's logo.
   --------------------------------------------------------------------------- */

const ORDER: AssetSource[] = ["auto", "company", "intermediary", "industry_report"];

const GROUP: Record<AssetSource, {
  heading: string; lead: string; tone: Tone; icon: string; askable: boolean;
}> = {
  auto: {
    heading: "We draw these", tone: "green", icon: "◆", askable: false,
    lead: "Nothing to upload. Each of these is rendered from figures already in your " +
          "issuer record — asking you for them would be asking twice.",
  },
  company: {
    heading: "Only you have these", tone: "needs", icon: "◉", askable: true,
    lead: "Your own mark, your own premises, your own people. Nobody else can " +
          "produce them and we will not invent them.",
  },
  intermediary: {
    heading: "Your intermediaries send these", tone: "accent", icon: "◈", askable: false,
    lead: "These belong to the Lead Manager and the Registrar and arrive with their " +
          "engagement packs. Do not go looking for them yourself.",
  },
  industry_report: {
    heading: "These come with the industry report", tone: "amber", icon: "◇", askable: false,
    lead: "The single largest block of images in a real filing, and not yours to draw. " +
          "They are exhibits inside the report you commission from a research agency, " +
          "and that agency's consent letter is what permits reproducing them.",
  },
};

const STATUS: Record<string, { label: string; tone: Tone }> = {
  supplied: { label: "In hand", tone: "green" },
  partial: { label: "Part supplied", tone: "amber" },
  generated: { label: "We draw it", tone: "green" },
  outstanding: { label: "Not yet", tone: "needs" },
  not_applicable: { label: "Not applicable", tone: "neutral" },
};

export default function AssetsPage() {
  const [res, setRes] = useState<AssetResult | null>(null);
  const [issuerName, setIssuerName] = useState<string | null>(null);
  const [err, setErr] = useState("");
  /* Filenames attached per slot — never the file bytes themselves, only the name, so
     this is cheap to keep in localStorage. Persists under ASSETS_ATTACHED_KEY (see
     lib/api.ts) so a step switch, a stray refresh, or a closed tab doesn't reset a
     promoter's progress back to "a button that does nothing". Re-validating against
     the backend would need the issuer written back, which the studio does — this page
     still only proposes. Cleared by the studio's IssuerStep when a wholesale new
     issuer is loaded, since a list of attached filenames means nothing against a
     different company's image slots. */
  const [attached, setAttachedRaw] = useState<Record<string, string[]>>({});

  // Every call site below already uses a functional update — wrap the setter so each
  // change persists right where it happens (see documents/page.tsx's setVersions for
  // why this avoids a separate watcher effect racing the restore effect on mount).
  const setAttached = (updater: (prev: Record<string, string[]>) => Record<string, string[]>) => {
    setAttachedRaw((prev) => {
      const next = updater(prev);
      persistKV(ASSETS_ATTACHED_KEY, JSON.stringify(next));
      return next;
    });
  };

  // Restore once, on mount. Falls back to IndexedDB if localStorage came back empty
  // (see lib/storage.ts) — a wipe of one still recovers from the other.
  useEffect(() => {
    (async () => {
      try {
        const saved = JSON.parse((await restoreKV(ASSETS_ATTACHED_KEY)) || "null");
        if (saved && typeof saved === "object") setAttachedRaw(saved);
      } catch {}
    })();
  }, []);

  const attach = (id: string, files: FileList | null) => {
    if (!files?.length) return;
    // Snapshot the names synchronously, now — files is the live FileList of the DOM
    // input, and the input's onChange handler clears it (e.target.value = "") right
    // after calling this, on the very next line. React defers the state updater below
    // until after that handler returns, so reading Array.from(files) lazily inside the
    // updater would see an already-emptied FileList. Pre-existing bug, found while
    // wiring up persistence for this state — fixed here since persisting an attach that
    // never captured a filename would have nothing real to persist.
    const names = Array.from(files).map((f) => f.name);
    setAttached((prev) => ({ ...prev, [id]: [...(prev[id] ?? []), ...names] }));
  };
  const detach = (id: string, name: string) =>
    setAttached((prev) => ({ ...prev, [id]: (prev[id] ?? []).filter((n) => n !== name) }));

  useEffect(() => {
    let dead = false;
    (async () => {
      try {
        const { issuer } = await loadIssuer();
        if (dead) return;
        setIssuerName(issuer?.identity?.legalName ?? "");
        const r = await api.assets(issuer);
        if (!dead) setRes(r);
      } catch (e: any) {
        if (!dead) { setErr(String(e?.message || e)); setIssuerName("Could not load"); }
      }
    })();
    return () => { dead = true; };
  }, []);

  const groups = useMemo(() => {
    if (!res) return [];
    return ORDER.map((src) => ({
      src,
      ...GROUP[src],
      items: res.items.filter((i) => i.source === src && i.applicable),
    })).filter((g) => g.items.length > 0);
  }, [res]);

  const s = res?.summary;

  return (
    <AppShell
      current="/assets" mainId="assets-main"
      crumb={<><b>{issuerName === null ? "Loading\u2026" : (issuerName || "Unnamed issuer")}</b>{s && ` \u00b7 ${s.applicable} image slots`}</>}
      badge={s && (s.requiredMissing > 0
        ? <Badge tone="needs" dot>{s.requiredMissing} required missing</Badge>
        : <Badge tone="green" dot>all required in hand</Badge>)}>

      <FirstRun id="assets-intro" title="Most of these pictures are not yours to find"
                next="Start with your company logo — it is the one thing nobody else can send us.">
        <p>
          A real SME prospectus carries between 57 and 135 images. Before you go hunting for
          them, read the four groups below: we draw some from figures you have already given,
          your Lead Manager and Registrar send their own, and the biggest block of all —
          the industry charts — arrives inside the research report you commission.
        </p>
        <p>
          That leaves a short list that genuinely needs you: your logo, your premises, your
          products and your people.
        </p>
      </FirstRun>

      <div className="sh-head">
        <div>
          <h1>Images</h1>
          <p>
            A real SME DRHP carries 57–135 images. Most of them are not yours to supply,
            so this is grouped by who owes each one rather than by where it lands.
          </p>
        </div>
      </div>

      {err && <Empty icon="⚠" title="The backend did not answer" body={err} />}
      {!res && !err && (
        <>
          <TilesSkeleton />
          <div className="as-groups">
            <section className="as-group t-neutral">
              <div style={{ padding: "var(--s-4) var(--s-6)" }}><RowsSkeleton n={5} sev={false} /></div>
            </section>
          </div>
        </>
      )}

      {res && s && (
        <>
          <div className="sh-tiles">
            <div className="ui-stat t-green">
              <div className="ui-statlabel">We draw</div>
              <div className="ui-statvalue">{s.generated}</div>
              <div className="ui-stathint">no upload needed</div>
            </div>
            <div className={"ui-stat t-" + (s.outstanding ? "needs" : "green")}>
              <div className="ui-statlabel">Still to collect</div>
              <div className="ui-statvalue">{s.outstanding}</div>
              <div className="ui-stathint">{s.supplied} of {s.toCollect} in hand</div>
            </div>
            <div className="ui-stat t-accent">
              <div className="ui-statlabel">Not your job</div>
              <div className="ui-statvalue">
                {(s.bySource.intermediary ?? 0) + (s.bySource.industry_report ?? 0)}
              </div>
              <div className="ui-stathint">held by others</div>
            </div>
            <div className={"ui-stat t-" + (s.requiredMissing ? "red" : "green")}>
              <div className="ui-statlabel">Required missing</div>
              <div className="ui-statvalue">{s.requiredMissing}</div>
              <div className="ui-stathint">the cover looks unfinished without these</div>
            </div>
          </div>

          <div className="as-groups">
            {groups.map((g) => (
              <section className={`as-group t-${g.tone}`} key={g.src}>
                <header className="as-grouphead">
                  <span className="as-groupicon" aria-hidden>{g.icon}</span>
                  <div>
                    <h2>{g.heading}</h2>
                    <p>{g.lead}</p>
                  </div>
                  <Badge tone={g.tone}>{g.items.length}</Badge>
                </header>

                <div className="as-rows">
                  {g.items.map((it) => (
                    <Row key={it.id} it={it} askable={g.askable}
                         files={attached[it.id] ?? []}
                         onAttach={(fl) => attach(it.id, fl)}
                         onDetach={(n) => detach(it.id, n)} />
                  ))}
                </div>
              </section>
            ))}
          </div>

          <p className="as-foot">
            Files attached here are held on this device until you load a different issuer
            in the studio — saving them onto the issuer record itself still happens there.
            Every slot left empty is drawn into the document as a named frame — the visual
            equivalent of <span className="ui-blank">[●]</span> — saying what belongs there
            and who owes it. Nothing is substituted, and no image is generated to fill a gap.
            You can see them in the <a href="/preview">document preview</a>.
          </p>
        </>
      )}
    </AppShell>
  );
}

function Row({ it, askable, files, onAttach, onDetach }: {
  it: AssetItem; askable: boolean; files: string[];
  onAttach: (f: FileList | null) => void; onDetach: (name: string) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  // Attaching in this session overrides the server status for this slot.
  const n = files.length;
  const want = it.expected ?? 0;
  const effective = !askable ? it.status
    : n === 0 ? it.status
    : want && n < want ? "partial"
    : "supplied";
  const st = STATUS[effective] ?? STATUS.outstanding;

  return (
    <div className={"as-row" + (over ? " is-over" : "")}
         onDragOver={askable ? (e) => { e.preventDefault(); setOver(true); } : undefined}
         onDragLeave={askable ? () => setOver(false) : undefined}
         onDrop={askable ? (e) => { e.preventDefault(); setOver(false); onAttach(e.dataTransfer.files); } : undefined}>
      <div className="as-rowmain">
        <div className="as-rowtitle">
          {it.title}
          {it.required && <span className="as-req" title="A filing without this reads as unfinished">required</span>}
        </div>
        <p className="as-rownote">{it.note}</p>
        <div className="as-rowmeta">
          <span>{it.chapter}</span>
          {it.expected != null && <span>· {n}/{it.expected} attached</span>}
          {it.typical && <span>· real filings carry {it.typical}</span>}
        </div>
        {n > 0 && (
          <ul className="as-files">
            {files.map((f) => (
              <li key={f}>
                <span>{f}</span>
                <button type="button" onClick={() => onDetach(f)}
                        aria-label={`Remove ${f}`}>×</button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="as-rowact">
        <Badge tone={st.tone} dot={effective === "outstanding"}>{st.label}</Badge>
        {askable && (
          <>
            <Button size="sm" variant="secondary" onClick={() => ref.current?.click()}>
              {n ? "Add more" : "Attach"}
            </Button>
            <input ref={ref} type="file" hidden multiple accept="image/*,.pdf"
                   aria-label={`Attach files for ${it.title}`}
                   onChange={(e) => { onAttach(e.target.files); e.target.value = ""; }} />
          </>
        )}
      </div>
    </div>
  );
}
