import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  // Never ship readable source to browsers.
  productionBrowserSourceMaps: false,
  poweredByHeader: false,
  compress: true,
  // Type errors fail the build instead of shipping.
  typescript: {
    ignoreBuildErrors: false,
  },
  images: {
    formats: ["image/avif", "image/webp"],
  },
  reactStrictMode: false,
  async rewrites() {
    const apiTarget =
      process.env.BACKEND_INTERNAL_URL ||
      (process.env.NODE_ENV === "production" ? "http://backend:8000" : process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000");
    return [
      {
        source: "/api/v1/:path*",
        destination: `${apiTarget}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
