import { NextResponse } from 'next/server';

import { OPS_AUTH_STATE_COOKIE, OPS_SESSION_COOKIE } from '@/lib/ops/session';

export async function POST() {
  const response = NextResponse.json({ signed_out: true });
  response.cookies.delete(OPS_SESSION_COOKIE);
  response.cookies.delete(OPS_AUTH_STATE_COOKIE);
  return response;
}
