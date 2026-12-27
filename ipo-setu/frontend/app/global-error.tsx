"use client";
/* The last resort, when not even the frame of the site can be drawn. It has to bring everything it needs with it. */
import React from "react";

export default function BrokenSite({ error }: { error: unknown }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, padding: "64px 24px", fontFamily: "system-ui, sans-serif", lineHeight: 1.6 }}>
        <title>IPO Setu stopped working</title>
        <main style={{ maxWidth: 560, margin: "0 auto" }}>
          <h1 style={{ fontSize: 28, lineHeight: 1.25, margin: "0 0 12px" }}>IPO Setu stopped working</h1>
          <p>Your draft is still in this browser, and your files are still on the server. Load the page again. If that does not help, send the line below to whoever runs this site.</p>
          <p><button type="button" onClick={() => window.location.reload()} style={{ font: "inherit", padding: "8px 16px", cursor: "pointer" }}>Load the page again</button></p>
          <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{error instanceof Error ? `${error.name}: ${error.message}` : String(error)}</pre>
        </main>
      </body>
    </html>
  );
}
