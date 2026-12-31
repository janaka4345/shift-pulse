import { NextResponse, type NextRequest } from 'next/server';

import { resolvePublicOrigin } from '@/lib/ops/origin';

const OPS_SESSION_COOKIE = 'sp_ops_session';

function isPublicOpsPath(pathname: string): boolean {
  return (
    pathname === '/ops/sign-in' ||
    pathname.startsWith('/api/ops/auth/')
  );
}

export function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (isPublicOpsPath(pathname)) {
    return NextResponse.next();
  }

  const sessionCookie = request.cookies.get(OPS_SESSION_COOKIE)?.value;
  if (!sessionCookie) {
    if (pathname.startsWith('/api/ops')) {
      return NextResponse.json(
        {
          type: 'https://shiftpulse.io/problems/unauthorized',
          title: 'Sign-in required',
          status: 401,
          detail: 'Please sign in to access your Organization Command Center.',
        },
        {
          status: 401,
          headers: { 'content-type': 'application/problem+json' },
        },
      );
    }

    const signInUrl = new URL('/ops/sign-in', resolvePublicOrigin(request));
    const nextPath = `${pathname}${search}`;
    if (nextPath && nextPath !== '/ops') {
      signInUrl.searchParams.set('next', nextPath);
    }
    return NextResponse.redirect(signInUrl, 307);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ['/ops/:path*', '/api/ops/:path*'],
};
