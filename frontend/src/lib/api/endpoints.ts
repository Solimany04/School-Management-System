/**
 * Typed endpoints. Every page, container and form talks to the backend only
 * through this module (`import { api } from "@/lib/api"`).
 *
 * Each resource exposes list / get / create / update / delete. Lists use DRF's
 * `{count, results}` page-number pagination.
 */
import { ITEM_PER_PAGE } from "@/lib/settings";
import { ApiError, apiFetch } from "./client";
import type * as T from "./types";

function resource<Item, Detail, Input>(path: string) {
  return {
    async list(params: T.ListParams = {}): Promise<T.ListResult<Item>> {
      const r = await apiFetch<{ count: number; results: Item[] }>(`${path}/`, {
        query: {
          page: params.page ?? 1,
          page_size: params.pageSize ?? ITEM_PER_PAGE,
          search: params.search,
          ordering: params.ordering,
          ...params.filters,
        },
      });
      return { items: r.results, count: r.count };
    },
    async get(id: string | number): Promise<Detail | null> {
      try {
        return await apiFetch<Detail>(`${path}/${id}/`);
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return null;
        throw e;
      }
    },
    create(input: Input): Promise<Item> {
      return apiFetch<Item>(`${path}/`, { method: "POST", body: input });
    },
    /** Partial update (PATCH): send only what changed, e.g. no password. */
    update(id: string | number, input: Partial<Input>): Promise<Item> {
      return apiFetch<Item>(`${path}/${id}/`, { method: "PATCH", body: input });
    },
    async delete(id: string | number): Promise<void> {
      await apiFetch<void>(`${path}/${id}/`, { method: "DELETE" });
    },
  };
}

const get =
  <R>(path: string) =>
  (): Promise<R> =>
    apiFetch<R>(path);

/** Django's `me`/`login` payload, mapped to the frontend's CurrentUser. */
type ApiUser = { id: number; username: string; role: T.UserRole; first_name: string };
const toCurrentUser = (u: ApiUser): T.CurrentUser => ({
  id: u.id,
  username: u.username,
  name: u.first_name || u.username,
  role: u.role,
});

export const api = {
  grades: resource<T.Grade, T.Grade, T.GradeInput>("/grades"),
  subjects: resource<T.Subject, T.Subject, T.SubjectInput>("/subjects"),
  classes: resource<T.Class, T.Class, T.ClassInput>("/classes"),
  teachers: resource<T.Teacher, T.TeacherDetail, T.TeacherInput>("/teachers"),
  students: resource<T.Student, T.StudentDetail, T.StudentInput>("/students"),
  parents: resource<T.Parent, T.Parent, T.ParentInput>("/parents"),
  lessons: resource<T.Lesson, T.Lesson, T.LessonInput>("/lessons"),
  exams: resource<T.Exam, T.Exam, T.ExamInput>("/exams"),
  assignments: resource<T.Assignment, T.Assignment, T.AssignmentInput>("/assignments"),
  results: resource<T.Result, T.Result, T.ResultInput>("/results"),
  attendance: resource<T.Attendance, T.Attendance, T.AttendanceInput>("/attendance"),
  /** Mark a whole class for one lesson and date; re-submitting updates earlier marks. */
  async markAttendance(input: T.BulkAttendanceInput): Promise<T.Attendance[]> {
    return apiFetch<T.Attendance[]>("/attendance/bulk/", { method: "POST", body: input });
  },
  events: resource<T.Event, T.Event, T.EventInput>("/events"),
  announcements: resource<T.Announcement, T.Announcement, T.AnnouncementInput>("/announcements"),

  /** A student's classmates: only the public fields the school allows (name, photo). */
  async classmates(params: T.ListParams = {}): Promise<T.ListResult<T.Classmate>> {
    const r = await apiFetch<{ count: number; results: T.Classmate[] }>("/students/classmates/", {
      query: { page: params.page ?? 1, page_size: params.pageSize ?? ITEM_PER_PAGE },
    });
    return { items: r.results, count: r.count };
  },

  /** The signed-in member's own school and its settings. 403 without a school. */
  getSchool: get<T.School>("/school/"),

  /** Small option lists for form selects (unpaginated). */
  lookups: {
    teachers: get<T.LookupTeacher[]>("/lookups/teachers/"),
    grades: get<T.Grade[]>("/lookups/grades/"),
    subjects: get<T.LookupSubject[]>("/lookups/subjects/"),
    classes: get<T.LookupClass[]>("/lookups/classes/"),
    /** A teacher gets only their own lessons. */
    lessons: get<T.LookupLesson[]>("/lookups/lessons/"),
  },

  /** Aggregates for the dashboards. */
  dashboard: {
    counts: get<Record<T.Role, number>>("/dashboard/counts/"),
    genderCounts: get<{ boys: number; girls: number }>("/dashboard/gender-counts/"),
    weeklyAttendance: get<T.WeeklyAttendance>("/dashboard/weekly-attendance/"),
    async studentAttendanceRate(studentId: string | number): Promise<number | null> {
      const r = await apiFetch<{ rate: number | null }>(`/students/${studentId}/attendance-rate/`);
      return r.rate;
    },
  },

  auth: {
    async login(username: string, password: string): Promise<T.LoginResult> {
      try {
        const user = await apiFetch<ApiUser>("/auth/login/", {
          method: "POST",
          body: { username, password },
        });
        return { ok: true, user: toCurrentUser(user) };
      } catch (e) {
        if (e instanceof ApiError && e.status === 429) {
          return { ok: false, error: "Too many attempts. Wait a minute and try again." };
        }
        return { ok: false, error: "Invalid username or password" };
      }
    },
    async logout(): Promise<void> {
      await apiFetch<void>("/auth/logout/", { method: "POST" });
    },
    /** The signed-in user, or null when there is no valid session. */
    async me(): Promise<T.CurrentUser | null> {
      try {
        return toCurrentUser(await apiFetch<ApiUser>("/auth/me/"));
      } catch (e) {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) return null;
        throw e;
      }
    },
  },
};

export type Api = typeof api;
