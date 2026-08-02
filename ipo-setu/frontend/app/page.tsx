"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Button, Badge } from "@/components/ui";
import { ThemeToggle } from "@/components/ThemeToggle";
import "./landing.css";

/* ---------------------------------------------------------------------------
   Every figure and every citation on this page is taken from the running
   system, not written for the page. The counts come from the rules registry
   (57), the evidence catalogue (65 items / 15 parties / 3 stages), the
   prospectus table of contents (36 chapters in 10 sections) and one validation
   pass over the bundled demo issuer (96 findings, all 96 carrying a citation).
   If the engine changes, these need to change with it — a landing page that
   overstates the product would contradict the product.
   --------------------------------------------------------------------------- */

const SPECIMEN = [
  {
    tone: "green", sev: "GREEN", rid: "EL-02",
    title: "Operating profit ≥ ₹1 crore in 2 of 3 preceding financial years",
    msg: "Satisfied in 3 of 3 years (FY2026: ₹181.69 mn, FY2025: ₹139.32 mn, FY2024: ₹115.07 mn).",
    cite: "Reg 229(6) ICDR (as amended w.e.f. March 8, 2025)",
  },
  {
    tone: "amber", sev: "AMBER", rid: "OS-01",
    title: "General corporate purposes ≤ 15% of issue size or ₹10 crore, whichever is lower",
    msg: "GCP amount is [●] at draft stage. On the disclosed issue size of ₹450.00 mn, GCP must not exceed ₹67.50 mn at the Prospectus stage.",
    cite: "SEBI ICDR (Amendment) Regulations, 2025 — SME GCP cap",
  },
  {
    tone: "needs", sev: "NEEDS INPUT", rid: "EV-01",
    title: "Certificates, consents and agreements backing the disclosures",
    msg: "2 items outstanding from the Depository (NSDL / CDSL): tripartite agreement among NSDL, the Company and the Registrar to the Issue; and the CDSL equivalent.",
    cite: "ICDR Schedule V/VI — disclosures must be supported",
  },
  {
    tone: "green", sev: "GREEN", rid: "XD-01",
    title: "Aggregate litigation against the issuer measured against net worth",
    msg: "Aggregate litigation against the issuer, its promoters and directors is ₹9.70 mn against net worth of ₹408.17 mn (2%).",
    cite: "BSE guidance to merchant bankers — published defects in offer documents",
  },
] as const;

const FEATURES = [
  { icon: "§", h: "57 rules, every one cited",
    p: "Eligibility, offer structure, arithmetic ties, disclosure completeness, evidence and exchange-review defects. Each finding names the regulation or exchange criterion it comes from, so you can argue with it." },
  { icon: "◑", h: "Missing data is a question",
    p: "The engine never guesses. An unknown renders as [●] — the filing convention itself — and becomes a task addressed to whoever can answer it. Empty, zero and unknown stay three different things." },
  { icon: "∑", h: "The model never writes a digit",
    p: "Narrative generation emits {{fact}} tokens that are substituted from the data model afterwards. A deterministic audit then flags any figure in the prose that does not trace back to a field." },
  { icon: "⌗", h: "36 chapters, data-driven",
    p: "A full Schedule VI table of contents across 10 sections. Chapters expand with the depth of what you supply rather than emitting the same boilerplate regardless of input." },
  { icon: "⚑", h: "Written for the company, not the banker",
    p: "Findings are turned around to face whoever holds the answer — 12 owners, each task naming the source document and the question in plain language." },
  { icon: "◇", h: "65-item evidence register",
    p: "Every disclosure is mapped to the certificate, consent or agreement that backs it, across 15 parties and three filing stages, with UDIN tracked where a professional must sign." },
] as const;

const STEPS = [
  { who: "You", h: "Company and offer basics",
    p: "Identity, capital structure, platform and mechanism. Anything you do not know yet is left explicitly unanswered rather than guessed." },
  { who: "The system", h: "Worklist",
    p: "The gaps come back as tasks grouped by who holds them — your CS, your statutory auditor, the RTA, the depositories, the merchant banker — each naming the document it comes from." },
  { who: "You", h: "Financials",
    p: "Three years of restated figures. Upload the audited statements and the extractor proposes values; you confirm each one." },
  { who: "You", h: "Documents and evidence",
    p: "Track the 65 certificates, consents and agreements against the disclosures they support, and see which are needed at DRHP versus RHP." },
  { who: "The system", h: "Diligence",
    p: "All 57 rules run. Findings are ranked RED, NEEDS INPUT, AMBER, GREEN, INFO — with the regulation quoted, not paraphrased." },
  { who: "Both", h: "AI draft",
    p: "Narrative sections are drafted from your data with every figure tokenised, then audited. Provenance is visible on the page: click a number, see the field it came from." },
  { who: "The system", h: "Generate",
    p: "A DRHP-shaped .docx across 36 chapters, plus the abridged DAP, both rendered from the same model so they cannot disagree." },
  { who: "You", h: "Review and certify",
    p: "Section-by-section approval with a due-diligence checklist. Nothing certifies while a blocking finding is open." },
] as const;

/* The audit exhibit, as [className, text] runs. Kept as data rather than nested
   template literals inside JSX — the escaping there is a trap and this reads better. */
const RULE = "  ────────────────────────────────────\n";
const EXHIBIT: [string, string][] = [
  ["", "  the model returns\n" + RULE + '  "Our revenue from operations grew to\n   '],
  ["tok", "{{rev.fy2026}}"],
  ["", " in FY2026 from\n   "],
  ["tok", "{{rev.fy2025}}"],
  ["", ", an increase of\n   "],
  ["tok", "{{rev.growth}}"],
  ["", '."\n\n  substitution, after the fact\n' + RULE +
       "  rev.fy2026  ← financials.fy2026.revenue\n" +
       "  rev.fy2025  ← financials.fy2025.revenue\n" +
       "  rev.growth  ← computed, both sourced\n\n  audit\n" + RULE + "  "],
  ["ok", "✓ 3 figures, 3 resolve to fields"],
  ["", "\n  "],
  ["ok", "✓ 0 unsourced digits in prose"],
  ["", "\n  "],
  ["cm", "adversarial mode plants a fake:"],
  ["", "\n  "],
  ["no", '✗ "₹512.40 mn" — no source field'],
];

const FAMILIES = [
  { k: "EL-01…13", v: "Eligibility — paid-up capital, operating profit, net worth, track record, conversion timing, negative declarations, leverage", n: "ICDR Ch. IX" },
  { k: "BSE / NSE", v: "Platform-specific listing criteria applied on top of the regulation", n: "exchange norms" },
  { k: "OS-01…18", v: "Offer structure — OFS caps, promoter contribution and lock-in, GCP ceiling, monitoring agency, allottees, application value", n: "Reg 228–268" },
  { k: "CS-01…11", v: "Consistency — every arithmetic tie between the register, the capital structure, the objects table and the financials", n: "internal" },
  { k: "CP-01…05", v: "Completeness — disclosure slots that must be filled before filing", n: "Schedule VI" },
  { k: "EV-01…05", v: "Evidence — certificates, consents and agreements that must exist behind the disclosures", n: "Schedule V/VI" },
  { k: "XD-01…12", v: "Exchange review — the defects BSE and NSE actually send observations on", n: "exchange guidance" },
  { k: "AD-01…02", v: "Advisory — risk-factor adequacy measured against what the data implies", n: "advisory" },
] as const;

const FAQ = [
  { q: "Does this file the document for me?",
    a: "No. It produces the draft offer document and the diligence record behind it. Filing runs through your merchant banker, who signs the due-diligence certificate. Nothing here replaces that — the system is built to make the banker's review faster, not to remove it." },
  { q: "Can the AI invent a number?",
    a: "Not by construction. The model is never given the authority to write digits: it emits {{fact}} tokens, and the substitution happens afterwards from the data model. A deterministic audit then walks the generated prose and flags any figure that does not resolve to a field. You can run the adversarial mode in the studio, which deliberately plants hallucinated figures, and watch the audit catch them." },
  { q: "Which version of the regulation does it enforce?",
    a: "The notified law — SEBI ICDR Chapter IX as amended by the gazette of 8 March 2025, plus the NSE and BSE SME bidding changes effective 1 July 2025. Proposals from the November 2024 consultation paper that were not carried into the gazette are deliberately not enforced, because filing against a proposal is worse than filing against nothing." },
  { q: "What happens to data I put in?",
    a: "The application runs against a local FastAPI backend and holds the issuer as a single JSON document validated against a JSON Schema at the API boundary. Nothing is sent anywhere unless you configure a live model provider for the narrative step; with none configured the AI step runs an offline mock and says so in the header." },
  { q: "How close is the output to a real filing?",
    a: "Structurally close and deliberately incomplete. The generator covers 36 chapters in the Schedule VI order and expands with the depth of the data you supply. Real SME filings run 430–490 pages, and the remaining distance is issuer-supplied substance — a commissioned industry report, the verbatim articles, upwards of a hundred filing-length risk factors. The system asks for those rather than fabricating them." },
  { q: "Is this a product I can buy?",
    a: "Not today. It is an entry to the SEBI TechSprint under Problem Statement 4. The section below sets out what a commercial shape would look like, marked as intent rather than as an offer." },
] as const;

export default function Landing() {
  const [stuck, setStuck] = useState(false);
  const sentinel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = sentinel.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setStuck(!e.isIntersecting), { threshold: 1 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  return (
    <div className="lp">
      <div ref={sentinel} aria-hidden style={{ height: 1 }} />

      <a className="skiplink" href="#main">Skip to content</a>
      <header className="lp-nav" data-stuck={stuck}>
        <nav className="lp-navin" aria-label="Primary">
          <Link href="/" className="lp-brand">
            <span className="lp-mark" aria-hidden>इ</span>IPO Setu
          </Link>
          <div className="lp-navlinks">
            <a href="#how">How it works</a>
            <a href="#audit">Numeric audit</a>
            <a href="#compliance">Compliance</a>
            <a href="#faq">FAQ</a>
          </div>
          <div className="lp-navcta">
            <ThemeToggle />
            <Link href="/studio"><Button variant="primary" size="sm">Open the studio</Button></Link>
          </div>
        </nav>
      </header>

      <main id="main">
        {/* ------------------------------------------------------------ hero */}
        <section className="lp-hero">
          <div className="lp-wrap lp-heroin">
            <Badge tone="accent" dot>SEBI TechSprint · Problem Statement 4</Badge>
            <h1 className="lp-h1">Draft an SME offer document that survives the exchange.</h1>
            <p className="lp-herosub">
              IPO Setu turns what an SME company already has — its board minutes, its audited
              financials, its shareholder register — into a DRHP-shaped draft, and shows the
              regulation behind every check it runs. Where a figure is unknown it prints{" "}
              <span className="ui-blank" title="Awaiting: the field that would fill it">[●]</span>{" "}
              and asks the person who can answer it. It never fills the gap for you.
            </p>
            <div className="lp-heroctas">
              <Link href="/studio"><Button variant="primary" size="lg">Open the studio →</Button></Link>
              <a href="#how"><Button variant="secondary" size="lg">See how it works</Button></a>
            </div>

            <dl className="lp-proof">
              <div><dt>57</dt><dd>validation rules across eligibility, structure, arithmetic and evidence</dd></div>
              <div><dt>96</dt><dd>findings on one demo issuer — every one carrying its citation</dd></div>
              <div><dt>36</dt><dd>chapters generated in Schedule VI order, across 10 sections</dd></div>
              <div><dt>65</dt><dd>evidence items mapped to 15 parties and 3 filing stages</dd></div>
            </dl>

            {/* Not a screenshot. These are the real components with real findings from a
                validation pass over the bundled demo issuer. */}
            <div className="lp-specimen">
              <div className="lp-specbar">
                <span className="lp-specdot" /><span className="lp-specdot" /><span className="lp-specdot" />
                <span className="lp-specttl">diligence · meridian precision components limited · 96 findings</span>
              </div>
              <div className="lp-specbody">
                {SPECIMEN.map((f) => (
                  <div key={f.rid} className={`lp-finding t-${f.tone}`}>
                    <span className="lp-findsev">{f.sev}</span>
                    <div>
                      <span className="lp-findrid">{f.rid}</span>
                      <div className="lp-findttl">{f.title}</div>
                      <p className="lp-findmsg">
                        {f.msg.split("[●]").map((part, i, all) => (
                          <span key={i}>
                            {part}
                            {i < all.length - 1 && <span className="ui-blank">[●]</span>}
                          </span>
                        ))}
                      </p>
                      <p className="ui-cite">{f.cite}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* -------------------------------------------------------- features */}
        <section className="lp-sec" id="product">
          <div className="lp-wrap">
            <div className="lp-sechead">
              <p className="lp-eyebrow">What it does</p>
              <h2 className="lp-h2">Built so that a reviewer can check it.</h2>
              <p className="lp-lede">
                An SME offer document is read adversarially — by the exchange, by SEBI, and
                eventually by an investor with a grievance. Everything here is shaped by that.
              </p>
            </div>
            <div className="lp-grid lp-g3">
              {FEATURES.map((f) => (
                <article className="lp-feat" key={f.h}>
                  <div className="lp-featicon" aria-hidden>{f.icon}</div>
                  <h3>{f.h}</h3>
                  <p>{f.p}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ---------------------------------------------------- how it works */}
        <section className="lp-sec" id="how">
          <div className="lp-wrap">
            <div className="lp-sechead">
              <p className="lp-eyebrow">How it works</p>
              <h2 className="lp-h2">Eight steps, and the system does four of them.</h2>
              <p className="lp-lede">
                The work you cannot delegate is marked. Everything else is derived from what you
                have already given, or asked for by name.
              </p>
            </div>
            <ol className="lp-steps">
              {STEPS.map((s, i) => (
                <li className="lp-step" key={s.h}>
                  <span className="lp-stepn" aria-hidden>{i + 1}</span>
                  <div>
                    <span className="lp-stepwho">{s.who}</span>
                    <h3>{s.h}</h3>
                    <p>{s.p}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* ----------------------------------------------------- numeric audit */}
        <section className="lp-sec" id="audit">
          <div className="lp-wrap">
            <div className="lp-sechead">
              <p className="lp-eyebrow">AI document generation</p>
              <h2 className="lp-h2">The model is never allowed to write a number.</h2>
              <p className="lp-lede">
                Hallucinated figures are the reason language models are not trusted near a
                prospectus. The fix here is structural rather than a matter of prompting well.
              </p>
            </div>
            <div className="lp-audit">
              <div>
                <pre className="lp-code"><code>{EXHIBIT.map(([cls, text], i) => (
                  cls ? <span key={i} className={cls}>{text}</span> : text
                ))}</code></pre>
              </div>
              <div>
                <h3 style={{ margin: "0 0 10px", fontSize: "var(--fs-lg)", fontWeight: 600 }}>
                  Why a token and not a careful prompt
                </h3>
                <p style={{ margin: "0 0 var(--s-4)", fontSize: "var(--fs-body)",
                            lineHeight: "var(--lh-body)", color: "var(--ink-2)",
                            maxWidth: "var(--measure)" }}>
                  A prompt that asks a model not to invent figures reduces the rate. It does not
                  reduce it to zero, and for a document that carries statutory liability the
                  difference between “rare” and “impossible” is the whole point. Removing digits
                  from the model’s output space makes the failure unrepresentable instead of
                  unlikely.
                </p>
                <p style={{ margin: "0 0 var(--s-6)", fontSize: "var(--fs-body)",
                            lineHeight: "var(--lh-body)", color: "var(--ink-2)",
                            maxWidth: "var(--measure)" }}>
                  Provenance then survives into the interface. Every figure in the drafted prose is
                  clickable and names the field it came from —{" "}
                  <span className="ui-prov is-sourced">₹181.69 mn<span className="ui-provmark" aria-hidden>✓</span></span>{" "}
                  is sourced;{" "}
                  <span className="ui-prov is-unsourced">₹512.40 mn<span className="ui-provmark" aria-hidden>?</span></span>{" "}
                  is not, and is never allowed to look the same.
                </p>
                <div className="lp-note">
                  <span aria-hidden>◑</span>
                  <div>
                    <b>The honest limit.</b> The audit guarantees that every figure traces to a
                    field you supplied. It cannot tell you that the figure you supplied is
                    correct — that is what the statutory auditor’s certificate is for, and the
                    evidence register tracks whether you have one.
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* -------------------------------------------------------- compliance */}
        <section className="lp-sec" id="compliance">
          <div className="lp-wrap">
            <div className="lp-sechead">
              <p className="lp-eyebrow">Compliance</p>
              <h2 className="lp-h2">Rules as data, with the citation attached.</h2>
              <p className="lp-lede">
                Every rule is a small function registered against an identifier, a category and the
                provision it enforces. On the bundled demo issuer all 96 findings carry a citation.
              </p>
            </div>
            <div className="lp-ledger">
              {FAMILIES.map((f) => (
                <div className="lp-lrow" key={f.k}>
                  <span className="lp-lkey">{f.k}</span>
                  <span className="lp-lval">{f.v}</span>
                  <span className="lp-lnum">{f.n}</span>
                </div>
              ))}
            </div>
            <div style={{ marginTop: "var(--s-6)" }} className="lp-note">
              <span aria-hidden>§</span>
              <div>
                <b>Notified law only.</b> Thresholds follow the gazette of 8 March 2025 — ₹1 crore
                operating profit in 2 of 3 preceding financial years, OFS capped at 20% of the
                issue and 50% of any seller’s holding, GCP at the lower of 15% or ₹10 crore,
                monitoring agency from ₹50 crore, 200 minimum allottees. Consultation-paper
                proposals that were not notified are not enforced.
              </div>
            </div>
          </div>
        </section>

        {/* --------------------------------------------------- security + data */}
        <section className="lp-sec" id="security">
          <div className="lp-wrap">
            <div className="lp-sechead">
              <p className="lp-eyebrow">Security and data handling</p>
              <h2 className="lp-h2">Unpublished price-sensitive information, treated as such.</h2>
            </div>
            <div className="lp-grid lp-g4">
              {[
                ["Runs where you put it", "A FastAPI backend and a Next.js front end. No managed multi-tenant store sits between you and your own draft."],
                ["Schema at the boundary", "The issuer is one JSON document validated against a JSON Schema on every write, so malformed data is rejected at the edge rather than discovered in chapter 14."],
                ["Model access is opt-in", "With no provider configured the AI step runs an offline mock and the header says so. Nothing leaves the machine by default."],
                ["Nothing certifies quietly", "Approval is per section and blocked while a RED finding is open. The certification state is derived, never set by hand."],
              ].map(([h, p]) => (
                <article className="lp-feat" key={h}>
                  <h3>{h}</h3><p>{p}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ------------------------------------- measured against real filings */}
        <section className="lp-sec" id="evidence">
          <div className="lp-wrap">
            <div className="lp-sechead">
              <p className="lp-eyebrow">Measured against real filings</p>
              <h2 className="lp-h2">No customer quotes. Three real DRHPs instead.</h2>
              <p className="lp-lede">
                This is a TechSprint entry with no users yet, so there is nothing honest to quote.
                What the output <em>can</em> be measured against is the filings it is meant to
                resemble — three real SME DRHPs, read and counted.
              </p>
            </div>
            <div className="lp-grid lp-g3">
              {[
                ["432–491", "pages across the three filings", "The structural target. Chapter weight in the generator is proportioned from what these actually spend on each section."],
                ["227–264k", "words per filing", "Where the remaining gap sits: issuer-supplied substance, not generator capability."],
                ["39–41", "annexures each", "The evidence register was derived from what these filings actually annexe, not from a reading of the regulation alone."],
              ].map(([n, l, p]) => (
                <article className="lp-feat" key={l}>
                  <div style={{ fontSize: "var(--fs-h1)", lineHeight: "var(--lh-h1)",
                                fontWeight: 600, letterSpacing: "var(--tr-h1)",
                                fontVariantNumeric: "tabular-nums" }}>{n}</div>
                  <h3 style={{ marginTop: 4, color: "var(--muted)", fontWeight: 500,
                               fontSize: "var(--fs-sm)" }}>{l}</h3>
                  <p style={{ marginTop: "var(--s-3)" }}>{p}</p>
                </article>
              ))}
            </div>
            <div style={{ marginTop: "var(--s-6)" }} className="lp-note">
              <span aria-hidden>◑</span>
              <div>
                <b>What this does not claim.</b> Structural fidelity is not regulatory approval. No
                document produced here has been filed, and the generator’s output is a draft for
                your merchant banker and legal counsel to work on — not a substitute for either.
              </div>
            </div>
          </div>
        </section>

        {/* ---------------------------------------------------------- pricing */}
        <section className="lp-sec" id="pricing">
          <div className="lp-wrap">
            <div className="lp-sechead">
              <p className="lp-eyebrow">Commercial model</p>
              <h2 className="lp-h2">Intended shape, not an offer.</h2>
              <p className="lp-lede">
                Nothing here is for sale today. This is what a deployment would plausibly look
                like, stated so the economics can be argued with rather than assumed.
              </p>
            </div>
            <div className="lp-grid lp-g3">
              {[
                { h: "Issuer", s: "One offer, start to filing",
                  p: ["The full eight-step studio", "36-chapter DRHP and the abridged DAP", "All 57 checks with citations", "Evidence register and worklist"] },
                { h: "Merchant banker", s: "Several issuers at once",
                  p: ["Everything in Issuer", "Diligence record exportable per issuer", "Shared evidence status across parties", "Review and certification trail"] },
                { h: "Exchange or regulator", s: "Read side",
                  p: ["Validation run against a submitted document", "Defect families mapped to observations", "No drafting surface", "Deployed inside your own boundary"] },
              ].map((t) => (
                <article className="lp-feat" key={t.h}>
                  <h3>{t.h}</h3>
                  <p style={{ color: "var(--muted)", marginBottom: "var(--s-4)" }}>{t.s}</p>
                  <div style={{ display: "flex", alignItems: "baseline", gap: 8,
                                marginBottom: "var(--s-4)" }}>
                    <span className="ui-blank">[●]</span>
                    <span style={{ fontSize: "var(--fs-sm)", color: "var(--muted)" }}>
                      not yet priced
                    </span>
                  </div>
                  <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 8 }}>
                    {t.p.map((li) => (
                      <li key={li} style={{ fontSize: "var(--fs-sm)", color: "var(--ink-2)",
                                            display: "flex", gap: 8 }}>
                        <span aria-hidden style={{ color: "var(--green)" }}>✓</span>{li}
                      </li>
                    ))}
                  </ul>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* -------------------------------------------------------------- FAQ */}
        <section className="lp-sec" id="faq">
          <div className="lp-wrap">
            <div className="lp-sechead">
              <p className="lp-eyebrow">Questions</p>
              <h2 className="lp-h2">The ones worth asking first.</h2>
            </div>
            <div className="lp-faq">
              {FAQ.map((f) => (
                <details key={f.q}>
                  <summary>{f.q}</summary>
                  <div>{f.a}</div>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* -------------------------------------------------------------- CTA */}
        <section className="lp-sec lp-cta">
          <div className="lp-wrap">
            <h2 className="lp-h2">The demo issuer is already loaded.</h2>
            <p className="lp-lede">
              Open the studio and run the full pass — worklist, diligence, drafted narrative with
              its audit, and both documents generated. No sign-up, because there is no account.
            </p>
            <div className="lp-ctarow">
              <Link href="/studio"><Button variant="primary" size="lg">Open the studio →</Button></Link>
              <a href="#how"><Button variant="secondary" size="lg">Read how it works</Button></a>
            </div>
          </div>
        </section>
      </main>

      <footer className="lp-foot">
        <div className="lp-wrap">
          <div className="lp-footgrid">
            <div>
              <Link href="/" className="lp-brand"><span className="lp-mark" aria-hidden>इ</span>IPO Setu</Link>
              <p style={{ marginTop: "var(--s-3)", fontSize: "var(--fs-sm)",
                          color: "var(--muted)", maxWidth: "34ch" }}>
                An SME IPO offer-document studio built on SEBI ICDR Chapter IX as notified.
              </p>
            </div>
            <div>
              <h3>Product</h3>
              <ul>
                <li><Link href="/studio">The studio</Link></li>
                <li><a href="#how">How it works</a></li>
                <li><a href="#audit">Numeric audit</a></li>
                <li><a href="#pricing">Commercial model</a></li>
              </ul>
            </div>
            <div>
              <h3>Compliance</h3>
              <ul>
                <li><a href="#compliance">Rules and citations</a></li>
                <li><a href="#evidence">Measured against filings</a></li>
                <li><a href="#security">Security and data</a></li>
              </ul>
            </div>
            <div>
              <h3>Reference</h3>
              <ul>
                <li><a href="https://www.sebi.gov.in" target="_blank" rel="noreferrer">SEBI</a></li>
                <li><a href="https://www.nseindia.com/products-services/emerge-sme-about" target="_blank" rel="noreferrer">NSE Emerge</a></li>
                <li><a href="https://www.bsesme.com" target="_blank" rel="noreferrer">BSE SME</a></li>
              </ul>
            </div>
          </div>
          <p className="lp-footnote">
            IPO Setu is a SEBI TechSprint entry under Problem Statement 4. It is not affiliated with
            SEBI, BSE or NSE, and it is not a merchant banker, a legal adviser or an auditor.
            Nothing it generates is a filing, an approval, or advice. A draft offer document must be
            reviewed and certified by a SEBI-registered merchant banker before it goes anywhere.
          </p>
        </div>
      </footer>
    </div>
  );
}
