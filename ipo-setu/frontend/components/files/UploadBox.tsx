"use client";
import React, { useRef, useState } from "react";
import { addFiles, cancelUpload, retryUpload, useUploads } from "@/lib/library";
import { bytes } from "@/lib/humanise";
import { Button } from "../ui";
import "./files.css";

const TYPES = ".pdf,.docx,.xlsx,.csv,.tsv,.txt,.md,.html,.htm,.png,.jpg,.jpeg,.tif,.tiff,.webp,.bmp";

/** A place to drop files, and what is on its way. `category` is the paper it is meant to be, when that is known. */
export function UploadBox({ category = "", limitMb, title = "Drop files here, or choose them", hint, small }: {
  category?: string; limitMb?: number; title?: string; hint?: React.ReactNode; small?: boolean;
}) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className={`up${small ? " is-small" : ""}${over ? " is-over" : ""}`}
         onDragOver={(e) => { e.preventDefault(); setOver(true); }}
         onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false); }}
         onDrop={(e) => { e.preventDefault(); setOver(false); addFiles(e.dataTransfer.files, category); }}>
      <p className="up-title">{over ? "Drop to upload" : title}</p>
      <p className="up-hint">
        {hint ?? <>PDF, scans and photos, Word, Excel, CSV, text or web pages{limitMb ? `, up to ${limitMb.toLocaleString("en-IN")} MB each` : ""}. You can go on working while they upload.</>}
      </p>
      <Button variant={small ? "secondary" : "primary"} size={small ? "sm" : "md"} onClick={() => input.current?.click()}>Choose files</Button>
      <input ref={input} type="file" multiple hidden accept={TYPES} aria-label={title}
             onChange={(e) => { if (e.target.files) addFiles(e.target.files, category); e.target.value = ""; }} />
    </div>
  );
}

/** Files on their way to the server, with what can be done about each. Nothing when there are none. */
export function UploadQueue() {
  const queue = useUploads();
  if (!queue.length) return null;
  return (
    <ul className="uq" aria-label="Files on their way">
      {queue.map((u) => (
        <li key={u.id} className="uq-row">
          <span className="uq-name">{u.name}</span>
          <span className="uq-state" role="status">
            {u.state === "waiting" ? "Waiting for its turn"
              : u.state === "failed" ? "Not uploaded"
              : u.state === "retrying" ? `Connection lost after ${bytes(u.sent)}. Trying again`
              : u.sent >= u.size ? "Finishing" : `${bytes(u.sent)} of ${bytes(u.size)}`}
          </span>
          <progress className="uq-bar" max={u.size || 1} value={u.sent} aria-label={`Upload of ${u.name}`} />
          <span className="uq-act">
            {u.state === "failed" && <Button size="sm" onClick={() => retryUpload(u.id)}>Try again</Button>}
            <Button size="sm" variant="ghost" onClick={() => cancelUpload(u.id)} aria-label={`${u.state === "failed" ? "Remove" : "Cancel"} ${u.name}`}>
              {u.state === "failed" ? "Remove" : "Cancel"}
            </Button>
          </span>
          {u.state === "failed" && u.error && <p className="uq-why" role="alert">{u.error}</p>}
        </li>
      ))}
    </ul>
  );
}
