export function resolvePublicOrigin(
  request: { url: string; headers: Pick<Headers, 'get'> },
  env: Record<string, string | undefined> = process.env,
): string {
  const configuredSiteUrl = env.SITE_URL?.trim();
  if (configuredSiteUrl) {
    try {
      return new URL(configuredSiteUrl).origin;
    } catch {
      // Fall through to forwarded headers / request.url
    }
  }

  const forwardedHost = request.headers
    .get('x-forwarded-host')
    ?.split(',')[0]
    ?.trim();
  const host =
    forwardedHost || request.headers.get('host')?.split(',')[0]?.trim();

  if (host && !host.startsWith('0.0.0.0')) {
    const forwardedProto = request.headers
      .get('x-forwarded-proto')
      ?.split(',')[0]
      ?.trim();
    const proto =
      forwardedProto ||
      (() => {
        try {
          return new URL(request.url).protocol.replace(/:$/, '');
        } catch {
          return 'https';
        }
      })();
    try {
      return new URL(`${proto}://${host}`).origin;
    } catch {
      // Fall through to request.url
    }
  }

  return new URL(request.url).origin;
}
