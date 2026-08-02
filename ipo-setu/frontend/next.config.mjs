import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,

  // Pin the workspace root to this directory. Next infers it from the nearest
  // lockfile, and an unrelated package-lock.json further up the tree made it pick
  // the home directory — which nests the standalone build under
  // .next/standalone/Documents/.../server.js and breaks the Dockerfile's
  // `COPY .next/standalone ./` + `CMD ["node","server.js"]`.
  turbopack: { root: dirname(fileURLToPath(import.meta.url)) },

  // Next 16 blocks dev resources requested from an origin it did not serve, which
  // silently prevents hydration — the page renders but nothing is interactive.
  // Both loopback spellings are the same machine here.
  allowedDevOrigins: ["127.0.0.1", "localhost"],

  // Self-contained server bundle for a lean Docker image (.next/standalone/server.js)
  output: "standalone",

  // API base for the FastAPI backend; override with NEXT_PUBLIC_API_BASE.
  // This default WINS over the one in lib/api.ts — Next inlines the value from here —
  // so the two must agree. 8471/3471 are deliberately uncommon so the dev servers do
  // not collide with whatever else is already bound to 8000/3000.
  //
  // 127.0.0.1 rather than localhost: localhost resolves to ::1 first here and the API
  // binds IPv4, so every call otherwise pays an IPv6 connect timeout before falling back.
  env: {
    NEXT_PUBLIC_API_BASE: process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8471",
  },
};

export default nextConfig;
