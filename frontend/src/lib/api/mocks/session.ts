/**
 * Mock session: who is "logged in".
 *
 * Precedence: the `mock_user` cookie set by mock login, then the
 * NEXT_PUBLIC_MOCK_ROLE env var (default "admin") mapped to a fixed demo user.
 * The real implementation will be a Django session cookie.
 */
import { cookies } from "next/headers";
import type { CurrentUser, Role } from "../types";
import { getDb } from "./db";

export const SESSION_COOKIE = "mock_user";

const ROLES: Role[] = ["admin", "teacher", "student", "parent"];

const DEMO_USER_ID: Record<Role, string> = {
  admin: "admin1",
  teacher: "teacher1",
  student: "student1",
  parent: "parent1",
};

export function findUserById(id: string): CurrentUser | null {
  const db = getDb();
  const admin = db.admins.find((u) => u.id === id);
  if (admin) {
    return { id: admin.id, username: admin.username, name: admin.username, role: "admin" };
  }
  const teacher = db.teachers.find((u) => u.id === id);
  if (teacher) {
    return { id: teacher.id, username: teacher.username, name: `${teacher.name} ${teacher.surname}`, role: "teacher" };
  }
  const student = db.students.find((u) => u.id === id);
  if (student) {
    return { id: student.id, username: student.username, name: `${student.name} ${student.surname}`, role: "student" };
  }
  const parent = db.parents.find((u) => u.id === id);
  if (parent) {
    return { id: parent.id, username: parent.username, name: `${parent.name} ${parent.surname}`, role: "parent" };
  }
  return null;
}

export function findUserByUsername(username: string): CurrentUser | null {
  // Ids equal usernames in the mock data.
  return findUserById(username);
}

export function mockRoleFromEnv(): Role {
  const role = process.env.NEXT_PUBLIC_MOCK_ROLE as Role | undefined;
  return role && ROLES.includes(role) ? role : "admin";
}

export async function currentMockUser(): Promise<CurrentUser> {
  const fromCookie = (await cookies()).get(SESSION_COOKIE)?.value;
  const user = fromCookie ? findUserById(fromCookie) : null;
  return user ?? findUserById(DEMO_USER_ID[mockRoleFromEnv()])!;
}
