/**
 * Types for the School Management System API (Django REST Framework, camelCase JSON).
 *
 * They mirror the DRF serializers in backend/apps (each app has a serializers.py). All ids are integers;
 * a person's id is their user id. Date-times are ISO 8601 strings, dates are
 * "YYYY-MM-DD" and lesson times are "HH:MM:SS".
 */

export const SEXES = ["MALE", "FEMALE"] as const;
export type Sex = (typeof SEXES)[number];

/** Every possible day, Sunday first. Which of them a school works is in its settings. */
export const WEEKDAYS = [
  "SUNDAY",
  "MONDAY",
  "TUESDAY",
  "WEDNESDAY",
  "THURSDAY",
  "FRIDAY",
  "SATURDAY",
] as const;
export type Weekday = (typeof WEEKDAYS)[number];

/** A role inside a school. */
export type Role = "admin" | "teacher" | "student" | "parent";

/** What `/api/auth/me/` reports: a school role, or "platform" for a platform admin without a school. */
export type UserRole = Role | "platform";

// ---------------------------------------------------------------------- school

export type SchoolSettings = {
  enabledLanguages: string[];
  defaultLanguage: string;
  currentBranding: Record<string, string>;
  classmateFields: string[];
  /** The days the school works, in week order. */
  workingDays: Weekday[];
  /** "HH:MM:SS" */
  dayStartsAt: string;
  dayEndsAt: string;
};

/** GET /api/school/: the school of the signed-in member. */
export type School = {
  id: number;
  slug: string;
  /** One value per language. */
  name: Record<string, string>;
  status: string;
  timezone: string;
  settings: SchoolSettings;
};

// ---------------------------------------------------------------- shared shapes

/** `{id, name, surname}`: a person embedded in another resource. */
export type PersonSummary = { id: number; name: string; surname: string };
export type SubjectRef = { id: number; name: string };
export type ClassRef = {
  id: number;
  name: string;
  capacity: number;
  gradeId: number;
  supervisorId: number | null;
};
export type ClassName = { id: number; name: string };

/** What list tables show about the lesson behind an exam or assignment. */
export type LessonSummary = {
  subject: SubjectRef;
  class: ClassName;
  teacher: PersonSummary;
};

// ---------------------------------------------------------------------- people

type PersonFields = {
  id: number;
  username: string;
  name: string;
  surname: string;
  email: string;
  createdAt: string;
};

type PersonDetails = {
  phone: string | null;
  address: string;
  img: string;
  bloodType: string;
  sex: Sex;
  birthday: string;
};

export type Teacher = PersonFields &
  PersonDetails & {
    subjectIds: number[];
    subjects: SubjectRef[];
    /** Classes this teacher supervises. */
    classes: ClassRef[];
  };

export type TeacherDetail = Teacher & {
  subjectCount: number;
  lessonCount: number;
  classCount: number;
};

export type Student = PersonFields &
  PersonDetails & {
    parentId: number;
    classId: number;
    /** Derived from the class. */
    gradeId: number;
    class: ClassRef;
  };

export type StudentDetail = Student & { class: ClassRef & { lessonCount: number } };

export type Parent = PersonFields & {
  phone: string;
  address: string;
  students: PersonSummary[];
};

/** A classmate's public card (what one student may see about another). */
export type Classmate = { id: number; name?: string; surname?: string; img?: string; email?: string };

// ------------------------------------------------------------------- academics

export type Grade = { id: number; level: number };

export type Subject = {
  id: number;
  name: string;
  teacherIds: number[];
  teachers: PersonSummary[];
};

export type Class = ClassRef & {
  grade: Grade;
  supervisor: PersonSummary | null;
};

export type Lesson = {
  id: number;
  name: string;
  day: Weekday;
  startTime: string;
  endTime: string;
  subjectId: number;
  classId: number;
  teacherId: number;
  subject: SubjectRef;
  class: ClassName;
  teacher: PersonSummary;
};

export type Exam = {
  id: number;
  title: string;
  startTime: string;
  endTime: string;
  lessonId: number;
  lesson: LessonSummary;
};

export type Assignment = {
  id: number;
  title: string;
  startDate: string;
  dueDate: string;
  lessonId: number;
  lesson: LessonSummary;
};

export type Result = {
  id: number;
  score: number;
  examId: number | null;
  assignmentId: number | null;
  studentId: number;
  // Flat, read-only columns for the results table.
  title: string;
  startTime: string;
  studentName: string;
  studentSurname: string;
  teacherName: string;
  teacherSurname: string;
  className: string;
};

export type Attendance = {
  id: number;
  date: string;
  present: boolean;
  studentId: number;
  lessonId: number;
  student: PersonSummary;
  lessonName: string;
};

// --------------------------------------------------------------- communication

export type Event = {
  id: number;
  title: string;
  description: string;
  startTime: string;
  endTime: string;
  classId: number | null;
  class: ClassName | null;
};

export type Announcement = {
  id: number;
  title: string;
  description: string;
  date: string;
  classId: number | null;
  class: ClassName | null;
};

// ---------------------------------------------------------------------- inputs

type PersonInput = {
  username: string;
  /** Required on create; leave out on update to keep the current password. */
  password?: string;
  name: string;
  surname: string;
  email?: string;
};

type PersonDetailsInput = {
  phone?: string | null;
  address: string;
  img?: string;
  bloodType: string;
  sex: Sex;
  /** "YYYY-MM-DD" */
  birthday: string;
};

export type GradeInput = { level: number };
export type SubjectInput = { name: string; teacherIds: number[] };
export type ClassInput = {
  name: string;
  capacity: number;
  gradeId: number;
  supervisorId: number | null;
};
export type TeacherInput = PersonInput & PersonDetailsInput & { subjectIds: number[] };
export type StudentInput = PersonInput & PersonDetailsInput & { parentId: number; classId: number };
export type ParentInput = PersonInput & { phone: string; address: string };
export type LessonInput = {
  name: string;
  day: Weekday;
  startTime: string;
  endTime: string;
  subjectId: number;
  classId: number;
  teacherId: number;
};
export type ExamInput = { title: string; startTime: string; endTime: string; lessonId: number };
export type AssignmentInput = {
  title: string;
  startDate: string;
  dueDate: string;
  lessonId: number;
};
export type ResultInput = {
  score: number;
  examId: number | null;
  assignmentId: number | null;
  studentId: number;
};
export type AttendanceInput = {
  date: string;
  present: boolean;
  studentId: number;
  lessonId: number;
};
export type BulkAttendanceInput = {
  lessonId: number;
  date: string;
  records: { studentId: number; present: boolean }[];
};
export type EventInput = {
  title: string;
  description: string;
  startTime: string;
  endTime: string;
  classId: number | null;
};
export type AnnouncementInput = {
  title: string;
  description: string;
  date: string;
  classId: number | null;
};

// -------------------------------------------------------------------- list API

export type ListParams = {
  /** 1-based page number. */
  page?: number;
  /** Items per page (defaults to ITEM_PER_PAGE, the API caps it at 100). */
  pageSize?: number;
  search?: string;
  /** Field name, "-" prefix for descending (e.g. "-date"). */
  ordering?: string;
  /** Query filters, camelCase like the API: `{ classId: "3" }`. */
  filters?: Record<string, string | number | undefined>;
};

export type ListResult<T> = { items: T[]; count: number };

// ----------------------------------------------------------------- lookups

export type LookupTeacher = PersonSummary;
export type LookupSubject = SubjectRef;
export type LookupClass = ClassRef & { studentCount: number };
export type LookupLesson = {
  id: number;
  name: string;
  classId: number;
  day: Weekday;
  /** "HH:MM" */
  startTime: string;
};

// -------------------------------------------------------------------- dashboard

export type WeeklyAttendance = { name: string; present: number; absent: number }[];

// ------------------------------------------------------------------------- auth

export type CurrentUser = {
  id: number;
  username: string;
  /** Display name: first name, or the username when it is blank. */
  name: string;
  role: UserRole;
};

export type LoginResult = { ok: true; user: CurrentUser } | { ok: false; error: string };
