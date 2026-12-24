import type { NextConfig } from "next";

// Development only: where `next dev` forwards /api and /memory (the server on this machine).
const folioApiOrigin = process.env.FOLIO_API_ORIGIN ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // The 서재 screens moved onto shelves (/skills, /guides, /notes).
  // Old links keep working: the list and the new-doc screen here, single docs in
  // app/(app)/library/[id] (they have to ask the doc for its kind first).
  async redirects() {
    return [
      { source: "/library", destination: "/skills", permanent: false },
      { source: "/library/new", destination: "/notes/new", permanent: false },
    ];
  },
  // Development convenience only: in production the reverse proxy sends /api/* and /memory/* to
  // the server before a request ever reaches Next.js.
  async rewrites() {
    // These are fixed when the image is built, so in production they could only point at the wrong place.
    if (process.env.NODE_ENV !== "development") return [];
    return [
      { source: "/api/:path*", destination: `${folioApiOrigin}/api/:path*` },
      { source: "/memory/:path*", destination: `${folioApiOrigin}/memory/:path*` },
    ];
  },
};

export default nextConfig;
