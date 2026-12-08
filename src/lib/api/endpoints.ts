/**
 * Typed endpoints. Every page, container and form talks to the backend only
 * through this module (`import { api } from "@/lib/api"`).
 *
 * Each resource exposes list / get / create / update / delete returning
 * Promises. In mock mode calls go to the mock backend; otherwise they hit the
 * Django REST API (DRF-style `{count, results}` pagination is assumed).
 */
import { ITEM_PER_PAGE } from "@/lib/settings";
import { USE_MOCKS, apiFetch } from "./client";
import { mockLogin, mockLogout, mockRequest } from "./mocks/server";
import { mockCurrentUser } from "./mocks/server";
import type * as T from "./types";

type Filters = Record<string, string | undefined>;

function mock<R>(resource: string, op: string, ...args: unknown[]): Promise<R> {
  return mockRequest(resource, op, args) as Promise<R>;
}

function resource<Item, Detail, Input, Entity>(name: string, path: string) {
  return {
    async list(params: T.ListParams<Filters> = {}): Promise<T.ListResult<Item>> {
      if (USE_MOCKS) return mock(name, "list", params);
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
      if (USE_MOCKS) return mock(name, "get", id);
      try {
        return await apiFetch<Detail>(`${path}/${id}/`);
      } catch (e) {
        if ((e as { status?: number }).status === 404) return null;
        throw e;
      }
    },
    async create(input: Input): Promise<Entity> {
      if (USE_MOCKS) return mock(name, "create", input);
      return apiFetch<Entity>(`${path}/`, { method: "POST", body: input });
    },
    async update(id: string | number, input: Input): Promise<Entity> {
      if (USE_MOCKS) return mock(name, "update", id, input);
      return apiFetch<Entity>(`${path}/${id}/`, { method: "PUT", body: input });
    },
    async delete(id: string | number): Promise<void> {
      if (USE_MOCKS) return mock(name, "delete", id);
      await apiFetch<void>(`${path}/${id}/`, { method: "DELETE" });
    },
  };
}

function read<R>(resourceName: string, op: string, path: string, ...args: unknown[]) {
  return async (): Promise<R> => {
    if (USE_MOCKS) return mock<R>(resourceName, op, ...args);
    return apiFetch<R>(path);
  };
}

export const api = {
  subjects: resource<T.SubjectListItem, T.SubjectListItem, T.SubjectInput, T.Subject>("subjects", "/subjects"),
  classes: resource<T.ClassListItem, T.ClassListItem, T.ClassInput, T.Class>("classes", "/classes"),
  teachers: resource<T.TeacherListItem, T.TeacherDetail, T.TeacherInput, T.Teacher>("teachers", "/teachers"),
  students: resource<T.StudentListItem, T.StudentDetail, T.StudentInput, T.Student>("students", "/students"),
  parents: resource<T.ParentListItem, T.ParentListItem, T.ParentInput, T.Parent>("parents", "/parents"),
  lessons: resource<T.LessonListItem, T.LessonListItem, T.LessonInput, T.Lesson>("lessons", "/lessons"),
  exams: resource<T.ExamListItem, T.ExamListItem, T.ExamInput, T.Exam>("exams", "/exams"),
  assignments: resource<T.AssignmentListItem, T.AssignmentListItem, T.AssignmentInput, T.Assignment>("assignments", "/assignments"),
  results: resource<T.ResultListItem, T.ResultListItem, T.ResultInput, T.Result>("results", "/results"),
  attendance: resource<T.AttendanceListItem, T.Attendance, T.AttendanceInput, T.Attendance>("attendance", "/attendance"),
  events: resource<T.EventListItem, T.EventListItem, T.EventInput, T.Event>("events", "/events"),
  announcements: resource<T.AnnouncementListItem, T.AnnouncementListItem, T.AnnouncementInput, T.Announcement>("announcements", "/announcements"),

  /** Small option lists used to populate form selects. */
  lookups: {
    teachers: read<T.LookupTeacher[]>("lookups", "teachers", "/lookups/teachers/"),
    grades: read<T.Grade[]>("lookups", "grades", "/lookups/grades/"),
    subjects: read<T.Subject[]>("lookups", "subjects", "/lookups/subjects/"),
    classes: read<T.LookupClass[]>("lookups", "classes", "/lookups/classes/"),
    lessons: read<T.LookupLesson[]>("lookups", "lessons", "/lookups/lessons/"),
  },

  /** Aggregates for the dashboards. */
  dashboard: {
    counts: read<Record<T.Role, number>>("dashboard", "counts", "/dashboard/counts/"),
    genderCounts: read<{ boys: number; girls: number }>("dashboard", "genderCounts", "/dashboard/gender-counts/"),
    weeklyAttendance: read<T.WeeklyAttendance>("dashboard", "weeklyAttendance", "/dashboard/weekly-attendance/"),
    async studentAttendanceRate(studentId: string): Promise<number | null> {
      if (USE_MOCKS) return mock("dashboard", "studentAttendanceRate", studentId);
      const r = await apiFetch<{ rate: number | null }>(`/students/${studentId}/attendance-rate/`);
      return r.rate;
    },
  },

  auth: {
    async login(username: string, password: string): Promise<T.LoginResult> {
      if (USE_MOCKS) return mockLogin(username, password);
      try {
        const user = await apiFetch<T.CurrentUser>("/auth/login/", {
          method: "POST",
          body: { username, password },
        });
        return { ok: true, user };
      } catch {
        return { ok: false, error: "Invalid username or password" };
      }
    },
    async logout(): Promise<void> {
      if (USE_MOCKS) return mockLogout();
      await apiFetch<void>("/auth/logout/", { method: "POST" });
    },
    /** Current session user. Mock: cookie from mock login, else NEXT_PUBLIC_MOCK_ROLE. */
    async getCurrentUser(): Promise<T.CurrentUser> {
      if (USE_MOCKS) return mockCurrentUser();
      return apiFetch<T.CurrentUser>("/auth/me/");
    },
  },
};

export type Api = typeof api;
