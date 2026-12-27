/** Where the tests find the server and the site. The site has the server's address built in, so both belong together. */
export const API = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8471";
export const SITE = process.env.SITE ?? "http://127.0.0.1:3471";
