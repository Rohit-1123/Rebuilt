import type { NextConfig } from "next";
import { version } from "./package.json";

const api = process.env.API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  output: process.env.STANDALONE ? "standalone" : undefined, // used by windows/build.ps1
  env: { NEXT_PUBLIC_VERSION: version },
  // Same origin for the browser, so the session cookie stays SameSite and there is no CORS.
  rewrites: async () => [{ source: "/api/:path*", destination: `${api}/api/:path*` }],
  experimental: {
    proxyTimeout: 600_000, // the default 30 s would cut off a large backup
    cpus: 2, // keeps builds from loading every core
    proxyClientMaxBodySize: "16mb", // the default 10 MB cuts off photos the API accepts (15 MB)
  },
};
export default config;
