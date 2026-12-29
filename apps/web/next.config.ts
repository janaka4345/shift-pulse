import path from 'node:path';
import type { NextConfig } from 'next';

const useStandalone =
  process.platform !== 'win32' || process.env.NEXT_OUTPUT_STANDALONE === '1';

const nextConfig: NextConfig = {
  ...(useStandalone ? { output: 'standalone' } : {}),
  outputFileTracingRoot: path.resolve(import.meta.dirname),
  reactStrictMode: true,
  poweredByHeader: false,
  experimental: {
    optimizePackageImports: ['@phosphor-icons/react'],
  },
};

export default nextConfig;
