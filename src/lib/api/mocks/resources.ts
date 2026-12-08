/**
 * Mock implementations of every resource. Called through the server action in
 * `server.ts`; they run on the server against the in-memory db.
 */
import { ITEM_PER_PAGE } from "@/lib/settings";
import type {
  AnnouncementListItem,
  AssignmentListItem,
  CurrentUser,
  ClassListItem,
  EventListItem,
  ExamListItem,
  LessonListItem,
  ListParams,
  ListResult,
  ParentListItem,
  ResultListItem,
  StudentDetail,
  StudentListItem,
  SubjectListItem,
  TeacherDetail,
  TeacherListItem,
  WeeklyAttendance,
} from "../types";
import { getDb, type MockDb } from "./db";
import { currentMockUser } from "./session";

type Filters = Record<string, string | undefined>;
type P = ListParams<Filters>;
type Row = Record<string, unknown>;

// ----------------------------------------------------------------- helpers

const has = (text: string | null | undefined, q: string) =>
  (text ?? "").toLowerCase().includes(q.toLowerCase());

function order<T>(items: T[], ordering?: string): T[] {
  if (!ordering) return items;
  const desc = ordering.startsWith("-");
  const key = desc ? ordering.slice(1) : ordering;
  return [...items].sort((a, b) => {
    const x = (a as Row)[key] as string | number;
    const y = (b as Row)[key] as string | number;
    return (x < y ? -1 : x > y ? 1 : 0) * (desc ? -1 : 1);
  });
}

function paginate<T>(all: T[], p: P): ListResult<T> {
  const size = p.pageSize ?? ITEM_PER_PAGE;
  const page = p.page && p.page > 0 ? p.page : 1;
  const sorted = order(all, p.ordering);
  return { items: sorted.slice(size * (page - 1), size * page), count: sorted.length };
}

function nextId(db: MockDb, table: string): number {
  return db.seq[table]++;
}

const iso = (d: string | Date) => new Date(d).toISOString();

function restrict(blockers: [boolean, string][]) {
  const hit = blockers.find(([b]) => b);
  if (hit) throw new Error(`Cannot delete: ${hit[1]}`);
}

/** Class ids the current user may see (null = all). Mirrors role-scoped querysets. */
function visibleClassIds(db: MockDb, user: CurrentUser): Set<number> | null {
  switch (user.role) {
    case "teacher":
      return new Set(db.lessons.filter((l) => l.teacherId === user.id).map((l) => l.classId));
    case "student": {
      const s = db.students.find((x) => x.id === user.id);
      return new Set(s ? [s.classId] : []);
    }
    case "parent":
      return new Set(db.students.filter((s) => s.parentId === user.id).map((s) => s.classId));
    default:
      return null;
  }
}

function lessonSummary(db: MockDb, lessonId: number) {
  const l = db.lessons.find((x) => x.id === lessonId)!;
  const subject = db.subjects.find((x) => x.id === l.subjectId)!;
  const cls = db.classes.find((x) => x.id === l.classId)!;
  const t = db.teachers.find((x) => x.id === l.teacherId)!;
  return {
    subject: { name: subject.name },
    class: { name: cls.name },
    teacher: { name: t.name, surname: t.surname },
  };
}

/** Lessons an exam/assignment may be seen through, by role. */
function lessonVisible(db: MockDb, user: CurrentUser, lessonId: number): boolean {
  const l = db.lessons.find((x) => x.id === lessonId);
  if (!l) return false;
  if (user.role === "teacher") return l.teacherId === user.id;
  const classes = visibleClassIds(db, user);
  return classes === null || classes.has(l.classId);
}

function lessonFilterMatch(db: MockDb, lessonId: number, f: Filters | undefined, search?: string) {
  const l = db.lessons.find((x) => x.id === lessonId)!;
  if (f?.classId && l.classId !== Number(f.classId)) return false;
  if (f?.teacherId && l.teacherId !== f.teacherId) return false;
  if (search) {
    const subject = db.subjects.find((x) => x.id === l.subjectId)!;
    if (!has(subject.name, search)) return false;
  }
  return true;
}

function assertUnique(rows: { id: string; username: string }[], username: string, selfId?: string) {
  if (rows.some((r) => r.username === username && r.id !== selfId)) {
    throw new Error(`Username "${username}" is already taken`);
  }
}

// -------------------------------------------------------------- resources

type Input = Record<string, unknown>;

const subjects = {
  list(p: P): ListResult<SubjectListItem> {
    const db = getDb();
    const rows = db.subjects
      .filter((s) => !p.search || has(s.name, p.search))
      .map((s) => ({
        ...s,
        teachers: db.teacherSubjects
          .filter((ts) => ts.subjectId === s.id)
          .map((ts) => db.teachers.find((t) => t.id === ts.teacherId)!),
      }));
    return paginate(rows, p);
  },
  get(id: number) {
    return subjects.list({ pageSize: 1e6 }).items.find((s) => s.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const s = { id: nextId(db, "subjects"), name: String(input.name) };
    db.subjects.push(s);
    setSubjectTeachers(db, s.id, input.teachers as string[] | undefined);
    return s;
  },
  update(id: number, input: Input) {
    const db = getDb();
    const s = db.subjects.find((x) => x.id === Number(id));
    if (!s) throw new Error("Subject not found");
    s.name = String(input.name);
    setSubjectTeachers(db, s.id, input.teachers as string[] | undefined);
    return s;
  },
  delete(id: number) {
    const db = getDb();
    restrict([[db.lessons.some((l) => l.subjectId === Number(id)), "subject has lessons"]]);
    db.subjects = db.subjects.filter((s) => s.id !== Number(id));
    db.teacherSubjects = db.teacherSubjects.filter((ts) => ts.subjectId !== Number(id));
  },
};

function setSubjectTeachers(db: MockDb, subjectId: number, teacherIds?: string[]) {
  db.teacherSubjects = db.teacherSubjects.filter((ts) => ts.subjectId !== subjectId);
  for (const teacherId of teacherIds ?? []) db.teacherSubjects.push({ teacherId, subjectId });
}

function setTeacherSubjects(db: MockDb, teacherId: string, subjectIds?: string[]) {
  db.teacherSubjects = db.teacherSubjects.filter((ts) => ts.teacherId !== teacherId);
  for (const s of subjectIds ?? []) db.teacherSubjects.push({ teacherId, subjectId: Number(s) });
}

const classes = {
  list(p: P): ListResult<ClassListItem> {
    const db = getDb();
    const rows = db.classes
      .filter((c) => !p.search || has(c.name, p.search))
      .filter((c) => !p.filters?.supervisorId || c.supervisorId === p.filters.supervisorId)
      .map((c) => ({
        ...c,
        supervisor: db.teachers.find((t) => t.id === c.supervisorId) ?? null,
        grade: db.grades.find((g) => g.id === c.gradeId)!,
      }));
    return paginate(rows, p);
  },
  get(id: number) {
    return classes.list({ pageSize: 1e6 }).items.find((c) => c.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const c = {
      id: nextId(db, "classes"),
      name: String(input.name),
      capacity: Number(input.capacity),
      gradeId: Number(input.gradeId),
      supervisorId: (input.supervisorId as string) || null,
    };
    if (db.classes.some((x) => x.name === c.name)) throw new Error("Class name already exists");
    db.classes.push(c);
    return c;
  },
  update(id: number, input: Input) {
    const db = getDb();
    const c = db.classes.find((x) => x.id === Number(id));
    if (!c) throw new Error("Class not found");
    Object.assign(c, {
      name: String(input.name),
      capacity: Number(input.capacity),
      gradeId: Number(input.gradeId),
      supervisorId: (input.supervisorId as string) || null,
    });
    return c;
  },
  delete(id: number) {
    const db = getDb();
    restrict([
      [db.students.some((s) => s.classId === Number(id)), "class has students"],
      [db.lessons.some((l) => l.classId === Number(id)), "class has lessons"],
    ]);
    db.classes = db.classes.filter((c) => c.id !== Number(id));
  },
};

const teachers = {
  list(p: P): ListResult<TeacherListItem> {
    const db = getDb();
    const rows = db.teachers
      .filter((t) => !p.search || has(t.name, p.search))
      .filter(
        (t) =>
          !p.filters?.classId ||
          db.lessons.some((l) => l.teacherId === t.id && l.classId === Number(p.filters!.classId))
      )
      .map((t) => ({
        ...t,
        subjects: db.teacherSubjects
          .filter((ts) => ts.teacherId === t.id)
          .map((ts) => db.subjects.find((s) => s.id === ts.subjectId)!),
        classes: db.classes.filter((c) => c.supervisorId === t.id),
      }));
    return paginate(rows, p);
  },
  get(id: string): TeacherDetail | null {
    const db = getDb();
    const t = db.teachers.find((x) => x.id === id);
    if (!t) return null;
    return {
      ...t,
      subjectCount: db.teacherSubjects.filter((ts) => ts.teacherId === id).length,
      lessonCount: db.lessons.filter((l) => l.teacherId === id).length,
      classCount: db.classes.filter((c) => c.supervisorId === id).length,
    };
  },
  create(input: Input) {
    const db = getDb();
    assertUnique(db.teachers, String(input.username));
    const username = String(input.username);
    const t = {
      id: username,
      username,
      name: String(input.name),
      surname: String(input.surname),
      email: (input.email as string) || null,
      phone: (input.phone as string) || null,
      address: String(input.address),
      img: (input.img as string) || null,
      bloodType: String(input.bloodType),
      sex: input.sex as "MALE" | "FEMALE",
      createdAt: new Date().toISOString(),
      birthday: iso(input.birthday as string),
    };
    db.teachers.push(t);
    setTeacherSubjects(db, t.id, input.subjects as string[] | undefined);
    return t;
  },
  update(id: string, input: Input) {
    const db = getDb();
    const t = db.teachers.find((x) => x.id === id);
    if (!t) throw new Error("Teacher not found");
    assertUnique(db.teachers, String(input.username), id);
    Object.assign(t, {
      username: String(input.username),
      name: String(input.name),
      surname: String(input.surname),
      email: (input.email as string) || null,
      phone: (input.phone as string) || null,
      address: String(input.address),
      img: (input.img as string) || t.img,
      bloodType: String(input.bloodType),
      sex: input.sex,
      birthday: iso(input.birthday as string),
    });
    setTeacherSubjects(db, t.id, input.subjects as string[] | undefined);
    return t;
  },
  delete(id: string) {
    const db = getDb();
    restrict([
      [db.lessons.some((l) => l.teacherId === id), "teacher has lessons"],
      [db.classes.some((c) => c.supervisorId === id), "teacher supervises a class"],
    ]);
    db.teachers = db.teachers.filter((t) => t.id !== id);
    db.teacherSubjects = db.teacherSubjects.filter((ts) => ts.teacherId !== id);
  },
};

const students = {
  list(p: P): ListResult<StudentListItem> {
    const db = getDb();
    const rows = db.students
      .filter((s) => !p.search || has(s.name, p.search))
      .filter(
        (s) =>
          !p.filters?.teacherId ||
          db.lessons.some((l) => l.teacherId === p.filters!.teacherId && l.classId === s.classId)
      )
      .filter((s) => !p.filters?.classId || s.classId === Number(p.filters.classId))
      .filter((s) => !p.filters?.parentId || s.parentId === p.filters.parentId)
      .map((s) => ({ ...s, class: db.classes.find((c) => c.id === s.classId)! }));
    return paginate(rows, p);
  },
  get(id: string): StudentDetail | null {
    const db = getDb();
    const s = db.students.find((x) => x.id === id);
    if (!s) return null;
    const cls = db.classes.find((c) => c.id === s.classId)!;
    return {
      ...s,
      class: { ...cls, lessonCount: db.lessons.filter((l) => l.classId === cls.id).length },
    };
  },
  create(input: Input) {
    const db = getDb();
    const username = String(input.username);
    assertUnique(db.students, username);
    const cls = db.classes.find((c) => c.id === Number(input.classId));
    if (cls && db.students.filter((s) => s.classId === cls.id).length >= cls.capacity) {
      throw new Error(`Class ${cls.name} is full`);
    }
    const s = {
      id: username,
      username,
      name: String(input.name),
      surname: String(input.surname),
      email: (input.email as string) || null,
      phone: (input.phone as string) || null,
      address: String(input.address),
      img: (input.img as string) || null,
      bloodType: String(input.bloodType),
      sex: input.sex as "MALE" | "FEMALE",
      createdAt: new Date().toISOString(),
      birthday: iso(input.birthday as string),
      parentId: String(input.parentId),
      classId: Number(input.classId),
      gradeId: Number(input.gradeId),
    };
    db.students.push(s);
    return s;
  },
  update(id: string, input: Input) {
    const db = getDb();
    const s = db.students.find((x) => x.id === id);
    if (!s) throw new Error("Student not found");
    assertUnique(db.students, String(input.username), id);
    Object.assign(s, {
      username: String(input.username),
      name: String(input.name),
      surname: String(input.surname),
      email: (input.email as string) || null,
      phone: (input.phone as string) || null,
      address: String(input.address),
      img: (input.img as string) || s.img,
      bloodType: String(input.bloodType),
      sex: input.sex,
      birthday: iso(input.birthday as string),
      parentId: String(input.parentId),
      classId: Number(input.classId),
      gradeId: Number(input.gradeId),
    });
    return s;
  },
  delete(id: string) {
    const db = getDb();
    db.results = db.results.filter((r) => r.studentId !== id);
    db.attendances = db.attendances.filter((a) => a.studentId !== id);
    db.students = db.students.filter((s) => s.id !== id);
  },
};

const parents = {
  list(p: P): ListResult<ParentListItem> {
    const db = getDb();
    const rows = db.parents
      .filter((x) => !p.search || has(x.name, p.search))
      .map((x) => ({ ...x, students: db.students.filter((s) => s.parentId === x.id) }));
    return paginate(rows, p);
  },
  get(id: string) {
    return parents.list({ pageSize: 1e6 }).items.find((x) => x.id === id) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    assertUnique(db.parents, String(input.username));
    const x = {
      id: String(input.username),
      username: String(input.username),
      name: String(input.name),
      surname: String(input.surname),
      email: (input.email as string) || null,
      phone: String(input.phone),
      address: String(input.address),
      createdAt: new Date().toISOString(),
    };
    db.parents.push(x);
    return x;
  },
  update(id: string, input: Input) {
    const db = getDb();
    const x = db.parents.find((p) => p.id === id);
    if (!x) throw new Error("Parent not found");
    Object.assign(x, input);
    return x;
  },
  delete(id: string) {
    const db = getDb();
    restrict([[db.students.some((s) => s.parentId === id), "parent has students"]]);
    db.parents = db.parents.filter((x) => x.id !== id);
  },
};

const lessons = {
  list(p: P): ListResult<LessonListItem> {
    const db = getDb();
    const rows = db.lessons
      .filter((l) => !p.filters?.classId || l.classId === Number(p.filters.classId))
      .filter((l) => !p.filters?.teacherId || l.teacherId === p.filters.teacherId)
      .filter((l) => {
        if (!p.search) return true;
        const s = lessonSummary(db, l.id);
        return has(s.subject.name, p.search) || has(s.teacher.name, p.search);
      })
      .map((l) => ({ ...l, ...lessonSummary(db, l.id) }));
    return paginate(rows, p);
  },
  get(id: number) {
    return lessons.list({ pageSize: 1e6 }).items.find((l) => l.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const l = {
      id: nextId(db, "lessons"),
      name: String(input.name),
      day: input.day as "MONDAY",
      startTime: iso(input.startTime as string),
      endTime: iso(input.endTime as string),
      subjectId: Number(input.subjectId),
      classId: Number(input.classId),
      teacherId: String(input.teacherId),
    };
    db.lessons.push(l);
    return l;
  },
  update(id: number, input: Input) {
    const db = getDb();
    const l = db.lessons.find((x) => x.id === Number(id));
    if (!l) throw new Error("Lesson not found");
    Object.assign(l, input);
    return l;
  },
  delete(id: number) {
    const db = getDb();
    const n = Number(id);
    restrict([
      [db.exams.some((e) => e.lessonId === n), "lesson has exams"],
      [db.assignments.some((a) => a.lessonId === n), "lesson has assignments"],
      [db.attendances.some((a) => a.lessonId === n), "lesson has attendance records"],
    ]);
    db.lessons = db.lessons.filter((l) => l.id !== n);
  },
};

const exams = {
  async list(p: P): Promise<ListResult<ExamListItem>> {
    const db = getDb();
    const user = await currentMockUser();
    const rows = db.exams
      .filter((e) => lessonFilterMatch(db, e.lessonId, p.filters, p.search))
      .filter((e) => lessonVisible(db, user, e.lessonId))
      .map((e) => ({ ...e, lesson: lessonSummary(db, e.lessonId) }));
    return paginate(rows, p);
  },
  async get(id: number) {
    return (await exams.list({ pageSize: 1e6 })).items.find((e) => e.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const e = {
      id: nextId(db, "exams"),
      title: String(input.title),
      startTime: iso(input.startTime as string),
      endTime: iso(input.endTime as string),
      lessonId: Number(input.lessonId),
    };
    db.exams.push(e);
    return e;
  },
  update(id: number, input: Input) {
    const db = getDb();
    const e = db.exams.find((x) => x.id === Number(id));
    if (!e) throw new Error("Exam not found");
    Object.assign(e, {
      title: String(input.title),
      startTime: iso(input.startTime as string),
      endTime: iso(input.endTime as string),
      lessonId: Number(input.lessonId),
    });
    return e;
  },
  delete(id: number) {
    const db = getDb();
    restrict([[db.results.some((r) => r.examId === Number(id)), "exam has results"]]);
    db.exams = db.exams.filter((e) => e.id !== Number(id));
  },
};

const assignments = {
  async list(p: P): Promise<ListResult<AssignmentListItem>> {
    const db = getDb();
    const user = await currentMockUser();
    const rows = db.assignments
      .filter((a) => lessonFilterMatch(db, a.lessonId, p.filters, p.search))
      .filter((a) => lessonVisible(db, user, a.lessonId))
      .map((a) => ({ ...a, lesson: lessonSummary(db, a.lessonId) }));
    return paginate(rows, p);
  },
  async get(id: number) {
    return (await assignments.list({ pageSize: 1e6 })).items.find((a) => a.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const a = {
      id: nextId(db, "assignments"),
      title: String(input.title),
      startDate: iso(input.startDate as string),
      dueDate: iso(input.dueDate as string),
      lessonId: Number(input.lessonId),
    };
    db.assignments.push(a);
    return a;
  },
  update(id: number, input: Input) {
    const db = getDb();
    const a = db.assignments.find((x) => x.id === Number(id));
    if (!a) throw new Error("Assignment not found");
    Object.assign(a, input);
    return a;
  },
  delete(id: number) {
    const db = getDb();
    restrict([[db.results.some((r) => r.assignmentId === Number(id)), "assignment has results"]]);
    db.assignments = db.assignments.filter((a) => a.id !== Number(id));
  },
};

const results = {
  async list(p: P): Promise<ListResult<ResultListItem>> {
    const db = getDb();
    const user = await currentMockUser();
    const rows: ResultListItem[] = [];
    for (const r of db.results) {
      const assessment = r.examId
        ? db.exams.find((e) => e.id === r.examId)
        : db.assignments.find((a) => a.id === r.assignmentId);
      const student = db.students.find((s) => s.id === r.studentId);
      if (!assessment || !student) continue;
      if (p.filters?.studentId && r.studentId !== p.filters.studentId) continue;
      if (user.role === "teacher" && !lessonVisible(db, user, assessment.lessonId)) continue;
      if (user.role === "student" && r.studentId !== user.id) continue;
      if (user.role === "parent" && student.parentId !== user.id) continue;
      if (p.search && !has(assessment.title, p.search) && !has(student.name, p.search)) continue;
      const lesson = lessonSummary(db, assessment.lessonId);
      rows.push({
        id: r.id,
        title: assessment.title,
        studentName: student.name,
        studentSurname: student.surname,
        teacherName: lesson.teacher.name,
        teacherSurname: lesson.teacher.surname,
        score: r.score,
        className: lesson.class.name,
        startTime: "startTime" in assessment ? assessment.startTime : assessment.startDate,
      });
    }
    return paginate(rows, p);
  },
  async get(id: number) {
    return (await results.list({ pageSize: 1e6 })).items.find((r) => r.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const examId = input.examId ? Number(input.examId) : null;
    const assignmentId = input.assignmentId ? Number(input.assignmentId) : null;
    if ((examId === null) === (assignmentId === null)) {
      throw new Error("A result must have exactly one of exam or assignment");
    }
    const r = {
      id: nextId(db, "results"),
      score: Number(input.score),
      examId,
      assignmentId,
      studentId: String(input.studentId),
    };
    db.results.push(r);
    return r;
  },
  update(id: number, input: Input) {
    const db = getDb();
    const r = db.results.find((x) => x.id === Number(id));
    if (!r) throw new Error("Result not found");
    r.score = Number(input.score);
    return r;
  },
  delete(id: number) {
    const db = getDb();
    db.results = db.results.filter((r) => r.id !== Number(id));
  },
};

const events = {
  async list(p: P): Promise<ListResult<EventListItem>> {
    const db = getDb();
    const visible = visibleClassIds(db, await currentMockUser());
    const date = p.filters?.date ? new Date(p.filters.date) : null;
    const rows = db.events
      .filter((e) => !p.search || has(e.title, p.search))
      .filter((e) => e.classId === null || visible === null || visible.has(e.classId))
      .filter((e) => {
        if (!date) return true;
        const from = new Date(date).setHours(0, 0, 0, 0);
        const to = new Date(date).setHours(23, 59, 59, 999);
        const t = new Date(e.startTime).getTime();
        return t >= from && t <= to;
      })
      .map((e) => ({ ...e, class: db.classes.find((c) => c.id === e.classId) ?? null }));
    return paginate(rows, p);
  },
  async get(id: number) {
    return (await events.list({ pageSize: 1e6 })).items.find((e) => e.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const e = {
      id: nextId(db, "events"),
      title: String(input.title),
      description: String(input.description),
      startTime: iso(input.startTime as string),
      endTime: iso(input.endTime as string),
      classId: input.classId ? Number(input.classId) : null,
    };
    db.events.push(e);
    return e;
  },
  update(id: number, input: Input) {
    const db = getDb();
    const e = db.events.find((x) => x.id === Number(id));
    if (!e) throw new Error("Event not found");
    Object.assign(e, input);
    return e;
  },
  delete(id: number) {
    const db = getDb();
    db.events = db.events.filter((e) => e.id !== Number(id));
  },
};

const announcements = {
  async list(p: P): Promise<ListResult<AnnouncementListItem>> {
    const db = getDb();
    const visible = visibleClassIds(db, await currentMockUser());
    const rows = db.announcements
      .filter((a) => !p.search || has(a.title, p.search))
      .filter((a) => a.classId === null || visible === null || visible.has(a.classId))
      .map((a) => ({ ...a, class: db.classes.find((c) => c.id === a.classId) ?? null }));
    return paginate(rows, p);
  },
  async get(id: number) {
    return (await announcements.list({ pageSize: 1e6 })).items.find((a) => a.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const a = {
      id: nextId(db, "announcements"),
      title: String(input.title),
      description: String(input.description),
      date: iso(input.date as string),
      classId: input.classId ? Number(input.classId) : null,
    };
    db.announcements.push(a);
    return a;
  },
  update(id: number, input: Input) {
    const db = getDb();
    const a = db.announcements.find((x) => x.id === Number(id));
    if (!a) throw new Error("Announcement not found");
    Object.assign(a, input);
    return a;
  },
  delete(id: number) {
    const db = getDb();
    db.announcements = db.announcements.filter((a) => a.id !== Number(id));
  },
};

const attendance = {
  list(p: P) {
    const db = getDb();
    const rows = db.attendances
      .filter((a) => !p.filters?.studentId || a.studentId === p.filters.studentId)
      .filter((a) => !p.filters?.lessonId || a.lessonId === Number(p.filters.lessonId));
    return paginate(rows, p);
  },
  get(id: number) {
    return getDb().attendances.find((a) => a.id === Number(id)) ?? null;
  },
  create(input: Input) {
    const db = getDb();
    const a = {
      id: nextId(db, "attendances"),
      date: iso(input.date as string),
      present: Boolean(input.present),
      studentId: String(input.studentId),
      lessonId: Number(input.lessonId),
    };
    db.attendances.push(a);
    return a;
  },
  update(id: number, input: Input) {
    const a = getDb().attendances.find((x) => x.id === Number(id));
    if (!a) throw new Error("Attendance not found");
    Object.assign(a, input);
    return a;
  },
  delete(id: number) {
    const db = getDb();
    db.attendances = db.attendances.filter((a) => a.id !== Number(id));
  },
};

// ---------------------------------------------------- lookups and dashboard

const lookups = {
  teachers: () => getDb().teachers.map(({ id, name, surname }) => ({ id, name, surname })),
  grades: () => getDb().grades,
  subjects: () => getDb().subjects,
  classes: () => {
    const db = getDb();
    return db.classes.map((c) => ({
      ...c,
      studentCount: db.students.filter((s) => s.classId === c.id).length,
    }));
  },
  /** Lessons the current user may attach exams to (teachers: own lessons). */
  lessons: async () => {
    const db = getDb();
    const user = await currentMockUser();
    return db.lessons
      .filter((l) => user.role !== "teacher" || l.teacherId === user.id)
      .map(({ id, name }) => ({ id, name }));
  },
};

const dashboard = {
  counts: () => {
    const db = getDb();
    return {
      admin: db.admins.length,
      teacher: db.teachers.length,
      student: db.students.length,
      parent: db.parents.length,
    };
  },
  genderCounts: () => {
    const db = getDb();
    return {
      boys: db.students.filter((s) => s.sex === "MALE").length,
      girls: db.students.filter((s) => s.sex === "FEMALE").length,
    };
  },
  weeklyAttendance: (): WeeklyAttendance => {
    const db = getDb();
    const days = ["Mon", "Tue", "Wed", "Thu", "Fri"];
    const out = days.map((name) => ({ name, present: 0, absent: 0 }));
    const today = new Date();
    const since = today.getDay() === 0 ? 6 : today.getDay() - 1;
    const monday = new Date(today);
    monday.setDate(today.getDate() - since);
    monday.setHours(0, 0, 0, 0);
    for (const a of db.attendances) {
      const d = new Date(a.date);
      if (d < monday) continue;
      const dow = d.getDay();
      if (dow < 1 || dow > 5) continue;
      out[dow - 1][a.present ? "present" : "absent"] += 1;
    }
    return out;
  },
  /** Percentage of present days this year, or null when no records. */
  studentAttendanceRate: (studentId: string): number | null => {
    const from = new Date(new Date().getFullYear(), 0, 1).getTime();
    const rows = getDb().attendances.filter(
      (a) => a.studentId === studentId && new Date(a.date).getTime() >= from
    );
    if (rows.length === 0) return null;
    return (rows.filter((a) => a.present).length / rows.length) * 100;
  },
};

export const mockResources = {
  subjects,
  classes,
  teachers,
  students,
  parents,
  lessons,
  exams,
  assignments,
  results,
  events,
  announcements,
  attendance,
  lookups,
  dashboard,
};
