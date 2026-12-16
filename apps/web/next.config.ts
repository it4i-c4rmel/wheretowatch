import type { NextConfig } from "next";

// Where the server (SSR + rewrites) reaches the FastAPI service.
// Rewrites are resolved at build time, so Docker passes this as a build arg.
const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/:path*` }];
  },
};

export default nextConfig;
