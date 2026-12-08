"use server";

/**
 * Single server action through which the API client reaches the mock backend.
 * Forms run in the browser, but the mock db lives on the server, so mutations
 * must cross the wire just like they will with the Django API.
 */
import { cookies } from "next/headers";
import type { CurrentUser, LoginResult } from "../types";
import { mockResources } from "./resources";
import {
  SESSION_COOKIE,
  currentMockUser,
  findUserByUsername,
} from "./session";

export async function mockRequest(
  resource: string,
  op: string,
  args: unknown[] = []
): Promise<unknown> {
  const res = (mockResources as unknown as Record<string, Record<string, unknown>>)[resource];
  const fn = res?.[op];
  if (typeof fn !== "function") {
    throw new Error(`Unknown mock endpoint ${resource}.${op}`);
  }
  return await fn(...args);
}

export async function mockLogin(username: string, password: string): Promise<LoginResult> {
  const user = findUserByUsername(username.trim());
  // Mock rule: any seeded username with a non-empty password is accepted.
  if (!user || !password) return { ok: false, error: "Invalid username or password" };
  (await cookies()).set(SESSION_COOKIE, user.id, { path: "/", httpOnly: true, sameSite: "lax" });
  return { ok: true, user };
}

export async function mockLogout(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
}

export async function mockCurrentUser(): Promise<CurrentUser> {
  return currentMockUser();
}
