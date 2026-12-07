const { withReticle } = require('@reticlehq/next');
/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.BACKEND_API_URL || "http://localhost:8000"}/api/:path*`,
      },
    ];
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains; preload" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(self), microphone=(self), geolocation=()" },
        ],
      },
    ];
  },
  // Allow the proxy to forward the full request body for uploads around/above
  // 10MB to the backend so the backend's own "File size must be under 10MB"
  // validation is the one that responds, rather than Next truncating the body
  // and failing the proxy with a generic 500.
  experimental: {
    middlewareClientMaxBodySize: "12mb",
  },
};

module.exports = withReticle(nextConfig);
