import { describe, expect, it } from 'vitest';
import { existsSync } from 'node:fs';
import path from 'node:path';

import robots from '@/app/robots';
import sitemap from '@/app/sitemap';
import {
  HERO_MEDIA,
  OG_IMAGE,
  buildMarketingMetadata,
  buildStructuredData,
} from '@/lib/seo';

describe('Public SEO surface', () => {
  it('generates sitemap entries for the public landing page', () => {
    const entries = sitemap();
    expect(entries.length).toBeGreaterThanOrEqual(1);
    const home = entries[0];
    expect(home.url).toMatch(/^https?:\/\/.+\/$/);
    expect(home.changeFrequency).toBe('weekly');
    expect(home.priority).toBe(1);
    expect(home.lastModified).toBeInstanceOf(Date);
  });

  it('generates robots rules allowing / and excluding /ops/ and /api/', () => {
    const config = robots();
    const rules = Array.isArray(config.rules) ? config.rules : [config.rules];
    expect(rules[0].userAgent).toBe('*');
    expect(rules[0].allow).toBe('/');
    expect(rules[0].disallow).toEqual(expect.arrayContaining(['/ops/', '/api/']));
    expect(config.sitemap).toMatch(/^https?:\/\/.+\/sitemap\.xml$/);
  });

  it('builds complete Next.js Metadata API fields with OG and Twitter cards', () => {
    const meta = buildMarketingMetadata();
    expect(meta.metadataBase).toBeInstanceOf(URL);
    expect(meta.alternates?.canonical).toBe('/');
    expect(String(meta.title)).toContain('ShiftPulse');
    expect(meta.description).toBeTruthy();

    expect(meta.openGraph).toMatchObject({
      type: 'website',
      siteName: 'ShiftPulse',
      images: [
        {
          url: OG_IMAGE.src,
          width: OG_IMAGE.width,
          height: OG_IMAGE.height,
          alt: OG_IMAGE.alt,
        },
      ],
    });

    expect(meta.twitter).toMatchObject({
      card: 'summary_large_image',
      images: [OG_IMAGE.src],
    });
  });

  it('builds valid JSON-LD graph for Organization and SoftwareApplication', () => {
    const graph = buildStructuredData();
    expect(graph['@context']).toBe('https://schema.org');
    expect(graph['@graph']).toHaveLength(2);

    const org = graph['@graph'].find((item) => item['@type'] === 'Organization');
    const app = graph['@graph'].find(
      (item) => item['@type'] === 'SoftwareApplication',
    );

    expect(org).toMatchObject({
      '@type': 'Organization',
      name: 'ShiftPulse',
    });
    expect(app).toMatchObject({
      '@type': 'SoftwareApplication',
      name: 'ShiftPulse',
      applicationCategory: 'BusinessApplication',
      operatingSystem: 'Web, iOS, Android',
    });
  });

  it('ships explicit-dimension optimized hero and OG media in public/', () => {
    expect(HERO_MEDIA.width).toBeGreaterThanOrEqual(800);
    expect(HERO_MEDIA.height).toBeGreaterThanOrEqual(450);
    expect(OG_IMAGE.width).toBe(1200);
    expect(OG_IMAGE.height).toBe(630);

    const publicDir = path.resolve(process.cwd(), 'public');
    expect(existsSync(path.join(publicDir, HERO_MEDIA.src.replace(/^\//, '')))).toBe(
      true,
    );
    expect(existsSync(path.join(publicDir, OG_IMAGE.src.replace(/^\//, '')))).toBe(
      true,
    );
  });
});
