import type { NextConfig } from 'next';
const config: NextConfig = { distDir: process.env.KNOWSPHERE_NEXT_DIST_DIR || '.next', async rewrites() { return [{ source: '/api/:path*', destination: `${process.env.KNOWSPHERE_BACKEND_URL || 'http://127.0.0.1:8000'}/:path*` }]; } };
export default config;
