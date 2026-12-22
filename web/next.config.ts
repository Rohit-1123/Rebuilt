import type { NextConfig } from "next";

const api = process.env.API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  output: process.env.STANDALONE ? "standalone" : undefined, // used by windows/build.ps1
  // Same origin for the browser, so the session cookie stays SameSite and there is no CORS.
  rewrites: async () => [{ source: "/api/:path*", destination: `${api}/api/:path*` }],
  experimental: {
    cpus: 2, // keeps builds from loading every core
    proxyClientMaxBodySize: "16mb", // the default 10 MB cuts off photos the API accepts (15 MB)
  },
};
export default config;
