/**
 * Entity types for the School Management System API.
 *
 * Mirrors the tutorial's database schema (safak/full-stack-school), camelCase.
 * This is the contract the Django API (v0.2+) is expected to satisfy.
 * All timestamps are ISO 8601 strings, as they would arrive over JSON.
 */

export const SEXES = ["MALE", "FEMALE"] as const;
export type Sex = (typeof SEXES)[number];

export const WEEKDAYS = [
  "MONDAY",
  "TUESDAY",
  "WEDNESDAY",
  "THURSDAY",
  "FRIDAY",
] as const;
export type Weekday = (typeof WEEKDAYS)[number];

export type Role = "admin" | "teacher" | "student" | "parent";

// ---------------------------------------------------------------- entities

export type Admin = {
  id: string;
  username: string;
};

export type Student = {
  id: string;
  username: string;
  name: string;
  surname: string;
  email: string | null;
  phone: string | null;
  address: string;
  img: string | null;
  bloodType: string;
  sex: Sex;
  createdAt: string;
  birthday: string;
  parentId: string;
  classId: number;
  gradeId: number;
};

export type Teacher = {
  id: string;
  username: string;
  name: string;
  surname: string;
  email: string | null;
  phone: string | null;
  address: string;
  img: string | null;
  bloodType: string;
  sex: Sex;
  createdAt: string;
  birthday: string;
};

export type Parent = {
  id: string;
  username: string;
  name: string;
  surname: string;
  email: string | null;
  phone: string;
  address: string;
  createdAt: string;
};

export type Grade = {
  id: number;
  level: number;
};

export type Class = {
  id: number;
  name: string;
  capacity: number;
  supervisorId: string | null;
  gradeId: number;
};

export type Subject = {
  id: number;
  name: string;
};

export type Lesson = {
  id: number;
  name: string;
  day: Weekday;
  startTime: string;
  endTime: string;
  subjectId: number;
  classId: number;
  teacherId: string;
};

export type Exam = {
  id: number;
  title: string;
  startTime: string;
  endTime: string;
  lessonId: number;
};

export type Assignment = {
  id: number;
  title: string;
  startDate: string;
  dueDate: string;
  lessonId: number;
};

export type Result = {
  id: number;
  score: number;
  examId: number | null;
  assignmentId: number | null;
  studentId: string;
};

export type Attendance = {
  id: number;
  date: string;
  present: boolean;
  studentId: string;
  lessonId: number;
};

export type Event = {
  id: number;
  title: string;
  description: string;
  startTime: string;
  endTime: string;
  classId: number | null;
};

export type Announcement = {
  id: number;
  title: string;
  description: string;
  date: string;
  classId: number | null;
};

// ------------------------------------------- list / detail representations
// List endpoints embed the related summaries the tables need, so the UI never
// has to make N+1 calls.

type LessonSummary = {
  subject: { name: string };
  class: { name: string };
  teacher: { name: string; surname: string };
};

export type StudentListItem = Student & { class: Class };
export type StudentDetail = Student & {
  class: Class & { lessonCount: number };
};
export type TeacherListItem = Teacher & {
  subjects: Subject[];
  classes: Class[];
};
export type TeacherDetail = Teacher & {
  subjectCount: number;
  lessonCount: number;
  classCount: number;
};
export type ParentListItem = Parent & { students: Student[] };
export type SubjectListItem = Subject & { teachers: Teacher[] };
export type ClassListItem = Class & {
  supervisor: Teacher | null;
  grade: Grade;
};
export type LessonListItem = Lesson & LessonSummary;
export type ExamListItem = Exam & { lesson: LessonSummary };
export type AssignmentListItem = Assignment & { lesson: LessonSummary };
export type ResultListItem = {
  id: number;
  title: string;
  studentName: string;
  studentSurname: string;
  teacherName: string;
  teacherSurname: string;
  score: number;
  className: string;
  startTime: string;
};
export type AttendanceListItem = Attendance;
export type EventListItem = Event & { class: Class | null };
export type AnnouncementListItem = Announcement & { class: Class | null };

// ------------------------------------------------------------------ inputs

type Dateish = string | Date;

export type SubjectInput = { name: string; teachers: string[] };
export type ClassInput = {
  name: string;
  capacity: number;
  gradeId: number;
  supervisorId?: string;
};
export type TeacherInput = {
  username: string;
  password?: string;
  name: string;
  surname: string;
  email?: string;
  phone?: string;
  address: string;
  img?: string;
  bloodType: string;
  birthday: Dateish;
  sex: Sex;
  subjects?: string[];
};
export type StudentInput = {
  username: string;
  password?: string;
  name: string;
  surname: string;
  email?: string;
  phone?: string;
  address: string;
  img?: string;
  bloodType: string;
  birthday: Dateish;
  sex: Sex;
  gradeId: number;
  classId: number;
  parentId: string;
};
export type ExamInput = {
  title: string;
  startTime: Dateish;
  endTime: Dateish;
  lessonId: number;
};
export type ParentInput = Omit<Parent, "id" | "createdAt">;
export type LessonInput = Omit<Lesson, "id">;
export type AssignmentInput = Omit<Assignment, "id">;
export type ResultInput = Omit<Result, "id">;
export type AttendanceInput = Omit<Attendance, "id">;
export type EventInput = Omit<Event, "id">;
export type AnnouncementInput = Omit<Announcement, "id">;

// --------------------------------------------------------------- list API

export type ListParams<F = Record<string, string | undefined>> = {
  /** 1-based page number. */
  page?: number;
  /** Items per page (defaults to ITEM_PER_PAGE). */
  pageSize?: number;
  search?: string;
  /** Field name, prefix with "-" for descending (e.g. "-date"). */
  ordering?: string;
  filters?: F;
};

export type ListResult<T> = {
  items: T[];
  count: number;
};

// ------------------------------------------------------------------- auth

export type CurrentUser = {
  id: string;
  username: string;
  name: string;
  role: Role;
};

export type LoginResult =
  | { ok: true; user: CurrentUser }
  | { ok: false; error: string };

export type LookupClass = Class & { studentCount: number };
export type LookupTeacher = Pick<Teacher, "id" | "name" | "surname">;
export type LookupLesson = Pick<Lesson, "id" | "name">;

export type WeeklyAttendance = {
  name: string;
  present: number;
  absent: number;
}[];
