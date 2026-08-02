/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Self-contained server bundle for a lean Docker image (.next/standalone/server.js)
  output: "standalone",
  // API base for the FastAPI backend; override with NEXT_PUBLIC_API_BASE.
  // This default WINS over the one in lib/api.ts — Next inlines the value from here — so the
  // two must agree. 8471/3471 are deliberately uncommon so the dev servers do not collide
  // with whatever else is already bound to 8000/3000.
  env: { NEXT_PUBLIC_API_BASE: process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8471" },
};
export default nextConfig;
