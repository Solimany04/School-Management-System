import { redirect } from "next/navigation";
import { api } from "@/lib/api";
import type { CurrentUser } from "@/lib/api";

/**
 * The signed-in user for a server component; sends the browser to /sign-in when the
 * session is missing or expired. This is UX only: the API enforces every permission.
 */
export async function requireUser(): Promise<CurrentUser> {
  const user = await api.auth.me();
  if (!user) redirect("/sign-in");
  return user;
}
