import { expect, test } from '@playwright/test';

test.describe('Public Landing Page & Edge Proxy Security', () => {
  test('renders / statically with SEO metadata, sitemap, robots, and isolated internal probes', async ({
    page,
    request,
  }) => {
    // 1. Internal liveness/readiness probes must return 404 through Caddy edge
    const healthz = await request.get('/healthz');
    expect(healthz.status()).toBe(404);

    const readyz = await request.get('/readyz');
    expect(readyz.status()).toBe(404);

    // Public API health endpoint is reachable through Caddy
    const apiHealth = await request.get('/api/health');
    expect(apiHealth.status()).toBe(200);
    const healthBody = (await apiHealth.json()) as {
      service: string;
      status: string;
    };
    expect(healthBody.service).toBe('shiftpulse-api');
    expect(healthBody.status).toBe('ok');

    // 2. Public / renders immediately with zero auth redirect
    const response = await page.goto('/', { waitUntil: 'domcontentloaded' });
    expect(response?.status()).toBe(200);
    expect(page.url()).not.toContain('/ops/sign-in');

    await expect(page).toHaveTitle(/ShiftPulse/i);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();

    // 3. SEO Metadata: description, Open Graph, and JSON-LD structured data
    const metaDescription = await page
      .locator('meta[name="description"]')
      .getAttribute('content');
    expect(metaDescription?.trim().length ?? 0).toBeGreaterThan(20);

    const ogTitle = await page
      .locator('meta[property="og:title"]')
      .getAttribute('content');
    expect(ogTitle).toMatch(/ShiftPulse/i);

    const jsonLdRaw = await page
      .locator('script[type="application/ld+json"]')
      .first()
      .textContent();
    expect(jsonLdRaw).toBeTruthy();
    const jsonLd = JSON.parse(jsonLdRaw ?? '{}') as Record<string, unknown>;
    expect(jsonLd['@context']).toBe('https://schema.org');

    // 4. robots.txt and sitemap.xml are served cleanly
    const robots = await request.get('/robots.txt');
    expect(robots.status()).toBe(200);
    expect(await robots.text()).toContain('Sitemap:');

    const sitemap = await request.get('/sitemap.xml');
    expect(sitemap.status()).toBe(200);
    expect(await sitemap.text()).toContain('<urlset');

    // 5. Primary CTA routes to /ops/sign-in
    const signInLink = page.getByRole('link', { name: /sign in/i }).first();
    await expect(signInLink).toBeVisible();
    await signInLink.click();
    await expect(page).toHaveURL(/\/ops\/sign-in/);
    await expect(
      page.getByRole('heading', { name: /Sign in to ShiftPulse/i }),
    ).toBeVisible();
  });
});
