/** @type {import('next').NextConfig} */
const nextConfig = {
  images: {
    remotePatterns: [{ hostname: "images.pexels.com" }],
    // Vercel Services (Beta) does not route /_next/image to the Next.js image
    // optimizer (it returns 404), so serve images as-is. Our icons are tiny PNGs.
    unoptimized: true,
  },

  // Dev only: proxy /api/* to Django so the browser sees ONE origin (cookies
  // and CSRF just work). In production Vercel routes /api to the Django
  // service itself (see the root vercel.json), so no rewrite is needed there.
  async rewrites() {
    if (process.env.NODE_ENV !== "development") return [];
    const django = process.env.DJANGO_DEV_URL ?? "http://localhost:8000";
    return [
      // Django URLs end with "/" (APPEND_SLASH). Next's default behaviour
      // strips trailing slashes with a 308 redirect, which would fight Django
      // and loop on POSTs. So we (1) set skipTrailingSlashRedirect below and
      // (2) always forward WITH a trailing slash.
      { source: "/api/:path*/", destination: `${django}/api/:path*/` },
      { source: "/api/:path*", destination: `${django}/api/:path*/` },
    ];
  },

  // Keep the URL exactly as the client sent it; do not redirect "/x/" to "/x".
  skipTrailingSlashRedirect: true,

  // Don't advertise the framework in an "X-Powered-By: Next.js" header.
  poweredByHeader: false,

  // Security headers on every page Next.js serves. Django sets its own on /api/*
  // (SecurityMiddleware + XFrameOptionsMiddleware).
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          // No other site may put the dashboard in an iframe (clickjacking).
          { key: "X-Frame-Options", value: "DENY" },
          // Browsers must trust the Content-Type we send, not guess it.
          { key: "X-Content-Type-Options", value: "nosniff" },
          // Other sites see only our origin in the Referer header, never a full URL.
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          // The app needs no camera, microphone or location.
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
