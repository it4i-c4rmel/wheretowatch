import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// Where the server (SSR + rewrites) reaches the FastAPI service.
// Rewrites are resolved at build time, so Docker passes this as a build arg.
const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  images: {
    // TMDB's CDN already serves each image in several sizes. Re-optimizing would only add
    // server work, so the loader picks one of those sizes and images load straight from it.
    loader: "custom",
    loaderFile: "./src/lib/image-loader.ts",
    imageSizes: [185, 342, 500],
    deviceSizes: [780, 1280],
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/:path*` }];
  },
};

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

export default withNextIntl(nextConfig);
