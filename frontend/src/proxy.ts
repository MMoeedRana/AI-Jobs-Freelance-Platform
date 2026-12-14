import { NextResponse, type NextRequest } from "next/server";

/**
 * Optimistic route guard: bounce visitors without a session hint away from /app.
 * This is UX only — the FastAPI backend authorises every request itself.
 */
export function proxy(request: NextRequest) {
  if (!request.cookies.has("nv_signed_in")) {
    const url = new URL("/login", request.url);
    url.searchParams.set("next", request.nextUrl.pathname);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/app/:path*"],
};
