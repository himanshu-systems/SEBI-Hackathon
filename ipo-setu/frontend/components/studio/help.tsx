import React from "react";
import { Term } from "../Explain";

/* What each step is, for someone who has never done this. Deliberately not a tooltip: a first-time user does not know
   there is anything to hover over. No figures of the law and no counts of checks: they change, and these words do not. */
export const STEP_HELP: { title: string; body: React.ReactNode; next: string }[] = [
  {
    title: "Tell us about your company and the money you want to raise",
    next: "Upload the papers you have, or fill in the fields under “First things first”.",
    body: (
      <>
        <p>
          You are making a <Term word="DRHP">Draft Red Herring Prospectus: the document you file with the exchange before an IPO. “Red herring” means the
          price is not fixed yet, so it is printed as [●] until you set it.</Term>, the document your company files before listing on{" "}
          <Term word="NSE Emerge or BSE SME">The two SME platforms. A smaller company lists here rather than on the main board, under a lighter set of
          rules: Chapter IX of SEBI’s ICDR Regulations.</Term>.
        </p>
        <p>What you leave blank is not a failure. It becomes a question for whoever can answer it, and is printed as [●] until then. A figure is never guessed for you.</p>
      </>
    ),
  },
  {
    title: "Your to-do list, sorted by who has to do it",
    next: "Open the first task of your own company. The fields are right below it.",
    body: (
      <>
        <p>Everything still missing, turned around to face the person who has it. Most of it already exists as a paper somewhere: you are fetching, not writing.</p>
        <p>The list can get longer as you fill things in. That is right: once your figures are known, questions can be asked that could not be asked before.</p>
      </>
    ),
  },
  {
    title: "Three years of audited figures",
    next: "Upload your audited accounts, or add the years and type the figures.",
    body: (
      <p>
        The <Term word="restated">Your audited accounts, presented again on one basis for all three years so that they can be compared. Your statutory
        auditor makes and signs this.</Term> figures of the last three financial years. Every rupee in the finished document comes from one of them.
      </p>
    ),
  },
  {
    title: "The papers behind each statement",
    next: "Mark what you already have as received, or upload it.",
    body: (
      <p>
        A statement in a prospectus is only as good as the paper behind it. This is the list of certificates, consents and agreements your company needs,
        with what each one proves, and which are needed only at the <Term word="RHP">Red Herring Prospectus: the later version, filed once the exchange has
        given its observations and the price band is set.</Term> stage.
      </p>
    ),
  },
  {
    title: "What the exchange would pick up on",
    next: "Start with “Blocking”, then go through the questions. Each opens the fields that answer it.",
    body: (
      <ul>
        <li><b>Blocking</b>: you cannot file until this is put right.</li>
        <li><b>Needs an answer</b>: a question, not a mistake. Somebody has to answer it.</li>
        <li><b>Confirm</b>: nothing wrong so far, but somebody has to look at it before you file.</li>
        <li><b>Passed</b>: nothing to do.</li>
      </ul>
    ),
  },
  {
    title: "The parts that can be drafted for you",
    next: "Press “Draft the texts”, read them, and accept or change each one. Press a figure to see where it comes from.",
    body: (
      <>
        <p>The description of your business, the risks and the industry chapter get a first draft. The AI is never allowed to write a figure: it leaves a marker, and the figure is put in from your data.</p>
        <p>“Test the checks” slips false sentences into a text on purpose, so that you can see them being caught.</p>
      </>
    ),
  },
  {
    title: "Make the documents",
    next: "Download both, and read the full one before you send it to your banker.",
    body: (
      <p>
        The full draft prospectus and the short <Term word="abridged prospectus">The cut-down version that goes out with the application form. Same facts, a
        few pages instead of hundreds.</Term>, both made from the same data.
      </p>
    ),
  },
  {
    title: "Reading and signing, chapter by chapter",
    next: "Open a chapter, read it, and approve it or send it back with a comment.",
    body: (
      <p>
        Your <Term word="merchant banker">The SEBI-registered lead manager who runs the issue and signs the due-diligence certificate.</Term> has to certify this
        document. Here you record who read what, so that their review starts from a checked draft and not from a blank page. It does not replace them.
      </p>
    ),
  },
];
