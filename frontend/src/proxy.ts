import { NextResponse, type NextRequest } from "next/server";

/**
 * Send visitors without a session cookie to /sign-in before any page renders.
 * Only a fast UX shortcut: an expired session still reaches the page, where
 * requireUser() redirects, and the API itself enforces every permission.
 */
export function proxy(request: NextRequest) {
  if (!request.cookies.has("sessionid")) {
    return NextResponse.redirect(new URL("/sign-in", request.url));
  }
  return NextResponse.next();
}

export const config = {
  // Everything except the sign-in page, the API (Django), Next internals and static files.
  matcher: ["/((?!sign-in|api/|_next/|.*\\.(?:png|jpg|jpeg|svg|ico|webp)$).*)"],
};
