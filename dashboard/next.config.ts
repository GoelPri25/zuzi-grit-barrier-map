import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  agentRules: false,
  // Lets the dev server be opened through a cloudflared tunnel (demo only).
  allowedDevOrigins: ["*.trycloudflare.com"],
};

export default nextConfig;
