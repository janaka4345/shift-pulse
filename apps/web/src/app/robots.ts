import type { MetadataRoute } from 'next';

import { getSiteOrigin } from '@/lib/seo';

export default function robots(): MetadataRoute.Robots {
  const baseUrl = getSiteOrigin();

  return {
    rules: {
      userAgent: '*',
      allow: '/',
      disallow: ['/ops/', '/api/'],
    },
    sitemap: `${baseUrl}/sitemap.xml`,
  };
}
