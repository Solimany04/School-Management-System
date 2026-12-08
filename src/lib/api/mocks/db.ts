/**
 * In-memory mock database, shaped like the tutorial's prisma/seed.ts
 * (safak/full-stack-school) but with readable demo data.
 *
 * It lives on `globalThis` so Next.js dev reloads and separate server bundles
 * (pages vs. server actions) share one instance. State is per server process
 * and resets on restart; it is a stand-in until the Django API exists.
 */
import {
  WEEKDAYS,
  type Admin,
  type Announcement,
  type Assignment,
  type Attendance,
  type Class,
  type Event,
  type Exam,
  type Grade,
  type Lesson,
  type Parent,
  type Result,
  type Student,
  type Subject,
  type Teacher,
} from "../types";

export type MockDb = {
  admins: Admin[];
  grades: Grade[];
  classes: Class[];
  subjects: Subject[];
  teachers: Teacher[];
  teacherSubjects: { teacherId: string; subjectId: number }[];
  parents: Parent[];
  students: Student[];
  lessons: Lesson[];
  exams: Exam[];
  assignments: Assignment[];
  results: Result[];
  attendances: Attendance[];
  events: Event[];
  announcements: Announcement[];
  /** Next auto-increment id per numeric-id table. */
  seq: Record<string, number>;
};

const FIRST_NAMES = [
  "Omar", "Layla", "Youssef", "Mariam", "Karim", "Nour", "Hassan", "Salma",
  "Tamer", "Dina", "Ahmed", "Hana", "Mostafa", "Rana", "Khaled", "Yara",
  "Ali", "Farah", "Ibrahim", "Mona",
];
const LAST_NAMES = [
  "Hassan", "Mansour", "Farouk", "Saleh", "Nasser", "Adel", "Fouad", "Ghanem",
  "Habib", "Ismail", "Kamel", "Lotfy", "Magdy", "Naguib", "Othman",
];
const SUBJECT_NAMES = [
  "Mathematics", "Science", "English", "History", "Geography",
  "Physics", "Chemistry", "Biology", "Computer Science", "Art",
];
const BLOOD_TYPES = ["A+", "B+", "O+", "O-", "AB+"];

const first = (i: number) => FIRST_NAMES[i % FIRST_NAMES.length];
const last = (i: number) => LAST_NAMES[i % LAST_NAMES.length];

function mondayOfThisWeek(): Date {
  const d = new Date();
  const since = d.getDay() === 0 ? 6 : d.getDay() - 1;
  d.setDate(d.getDate() - since);
  d.setHours(0, 0, 0, 0);
  return d;
}

function at(base: Date, dayOffset: number, hour: number, minute = 0): string {
  const d = new Date(base);
  d.setDate(d.getDate() + dayOffset);
  d.setHours(hour, minute, 0, 0);
  return d.toISOString();
}

function seed(): MockDb {
  const monday = mondayOfThisWeek();
  const now = new Date();
  const createdAt = now.toISOString();
  const yearsAgo = (y: number) => {
    const d = new Date();
    d.setFullYear(d.getFullYear() - y);
    return d.toISOString();
  };

  const admins: Admin[] = [
    { id: "admin1", username: "admin1" },
    { id: "admin2", username: "admin2" },
  ];

  const grades: Grade[] = Array.from({ length: 6 }, (_, i) => ({
    id: i + 1,
    level: i + 1,
  }));

  const subjects: Subject[] = SUBJECT_NAMES.map((name, i) => ({
    id: i + 1,
    name,
  }));

  const teachers: Teacher[] = Array.from({ length: 15 }, (_, k) => {
    const i = k + 1;
    return {
      id: `teacher${i}`,
      username: `teacher${i}`,
      name: first(k),
      surname: last(k),
      email: `teacher${i}@example.com`,
      phone: `010-5550-${1000 + i}`,
      address: `${i} Corniche St, Cairo`,
      img: null,
      bloodType: BLOOD_TYPES[k % BLOOD_TYPES.length],
      sex: i % 2 === 0 ? "MALE" : "FEMALE",
      createdAt,
      birthday: yearsAgo(30 + (k % 10)),
    };
  });
  const teacherSubjects = teachers.map((t, k) => ({
    teacherId: t.id,
    subjectId: (k % 10) + 1,
  }));

  const classes: Class[] = Array.from({ length: 6 }, (_, k) => ({
    id: k + 1,
    name: `${k + 1}A`,
    capacity: 15 + (k % 6),
    supervisorId: `teacher${k + 1}`,
    gradeId: k + 1,
  }));

  const lessons: Lesson[] = Array.from({ length: 30 }, (_, k) => {
    const i = k + 1;
    const dayIdx = k % WEEKDAYS.length;
    const hour = 8 + (Math.floor(k / WEEKDAYS.length) % 6);
    return {
      id: i,
      name: `${SUBJECT_NAMES[i % 10]} ${((i % 6) + 1)}A`,
      day: WEEKDAYS[dayIdx],
      startTime: at(monday, dayIdx, hour),
      endTime: at(monday, dayIdx, hour + 1),
      subjectId: (i % 10) + 1,
      classId: (i % 6) + 1,
      teacherId: `teacher${(i % 15) + 1}`,
    };
  });

  const parents: Parent[] = Array.from({ length: 25 }, (_, k) => {
    const i = k + 1;
    return {
      id: `parent${i}`,
      username: `parent${i}`,
      name: first(k + 3),
      surname: last(k + 5),
      email: `parent${i}@example.com`,
      phone: `011-5550-${2000 + i}`,
      address: `${i} Nile Ave, Giza`,
      createdAt,
    };
  });

  const students: Student[] = Array.from({ length: 50 }, (_, k) => {
    const i = k + 1;
    return {
      id: `student${i}`,
      username: `student${i}`,
      name: first(k + 1),
      surname: last(k + 2),
      email: `student${i}@example.com`,
      phone: `012-5550-${3000 + i}`,
      address: `${i} Garden St, Cairo`,
      img: null,
      bloodType: BLOOD_TYPES[(k + 2) % BLOOD_TYPES.length],
      sex: i % 2 === 0 ? "MALE" : "FEMALE",
      createdAt,
      birthday: yearsAgo(6 + ((i % 6) + 1)),
      parentId: `parent${Math.ceil(i / 2) % 25 || 25}`,
      classId: (i % 6) + 1,
      gradeId: (i % 6) + 1,
    };
  });

  const exams: Exam[] = Array.from({ length: 10 }, (_, k) => ({
    id: k + 1,
    title: `Exam ${k + 1}`,
    startTime: at(monday, k % 5, 9),
    endTime: at(monday, k % 5, 11),
    lessonId: ((k + 1) % 30) + 1,
  }));

  const assignments: Assignment[] = Array.from({ length: 10 }, (_, k) => ({
    id: k + 1,
    title: `Assignment ${k + 1}`,
    startDate: at(monday, k % 5, 8),
    dueDate: at(monday, (k % 5) + 2, 17),
    lessonId: ((k + 1) % 30) + 1,
  }));

  const results: Result[] = Array.from({ length: 10 }, (_, k) => {
    const i = k + 1;
    return {
      id: i,
      score: 70 + ((i * 7) % 30),
      studentId: `student${i}`,
      examId: i <= 5 ? i : null,
      assignmentId: i <= 5 ? null : i - 5,
    };
  });

  // Attendance for the first 10 school days so the weekly chart has data.
  const attendances: Attendance[] = [];
  let attId = 1;
  for (let day = 0; day < 5; day++) {
    for (let s = 1; s <= 10; s++) {
      attendances.push({
        id: attId++,
        date: at(monday, day, 8),
        present: (s + day) % 4 !== 0,
        studentId: `student${s}`,
        lessonId: ((s + day) % 30) + 1,
      });
    }
  }

  const events: Event[] = Array.from({ length: 5 }, (_, k) => ({
    id: k + 1,
    title: `Event ${k + 1}`,
    description: `Description for Event ${k + 1}`,
    startTime: at(now, 0, 10 + k),
    endTime: at(now, 0, 11 + k),
    classId: k === 0 ? null : (k % 5) + 1,
  }));

  const announcements: Announcement[] = Array.from({ length: 5 }, (_, k) => ({
    id: k + 1,
    title: `Announcement ${k + 1}`,
    description: `Description for Announcement ${k + 1}`,
    date: at(now, -k, 9),
    classId: k === 0 ? null : (k % 5) + 1,
  }));

  return {
    admins,
    grades,
    classes,
    subjects,
    teachers,
    teacherSubjects,
    parents,
    students,
    lessons,
    exams,
    assignments,
    results,
    attendances,
    events,
    announcements,
    seq: {
      classes: classes.length + 1,
      subjects: subjects.length + 1,
      lessons: lessons.length + 1,
      exams: exams.length + 1,
      assignments: assignments.length + 1,
      results: results.length + 1,
      attendances: attendances.length + 1,
      events: events.length + 1,
      announcements: announcements.length + 1,
    },
  };
}

const g = globalThis as unknown as { __mockDb?: MockDb };

export function getDb(): MockDb {
  if (!g.__mockDb) g.__mockDb = seed();
  return g.__mockDb;
}
