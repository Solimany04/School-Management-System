import { z } from "zod";
import { SEXES, WEEKDAYS } from "@/lib/api/types";
import type {
  AnnouncementInput,
  AssignmentInput,
  AttendanceInput,
  ClassInput,
  EventInput,
  ExamInput,
  LessonInput,
  ParentInput,
  ResultInput,
  StudentInput,
  SubjectInput,
  TeacherInput,
} from "@/lib/api/types";

/** A Date as the API's "YYYY-MM-DD" (local calendar day, not shifted to UTC). */
export const toIsoDate = (d: Date): string =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** Empty password = "keep the current one", so leave it out of the request. */
const withPassword = (password?: string) => (password ? { password } : {});

export const subjectSchema = z.object({
  id: z.coerce.number().optional(),
  name: z.string().min(1, "Subject name is required!"),
  teachers: z.array(z.string()), //teacher ids
});

export type SubjectSchema = z.output<typeof subjectSchema>;
/** Form field values before zod coercion (z.coerce fields are unknown on the input side in zod 4). */
export type SubjectSchemaFormInput = z.input<typeof subjectSchema>;

export const classSchema = z.object({
  id: z.coerce.number().optional(),
  name: z.string().min(1, "Class name is required!"),
  capacity: z.coerce.number().min(1, "Capacity is required!"),
  gradeId: z.coerce.number().min(1, "Grade is required!"),
  supervisorId: z.coerce.string().optional(),
});

export type ClassSchema = z.output<typeof classSchema>;
/** Form field values before zod coercion (z.coerce fields are unknown on the input side in zod 4). */
export type ClassSchemaFormInput = z.input<typeof classSchema>;

export const teacherSchema = z.object({
  id: z.coerce.number().optional(),
  username: z
    .string()
    .min(3, "Username must be at least 3 characters long!")
    .max(20, "Username must be at most 20 characters long!"),
  password: z
    .string()
    .min(8, "Password must be at least 8 characters long!")
    .optional()
    .or(z.literal("")),
  name: z.string().min(1, "First name is required!"),
  surname: z.string().min(1, "Last name is required!"),
  email: z.email("Invalid email address!")
    .optional()
    .or(z.literal("")),
  phone: z.string().optional(),
  address: z.string(),
  img: z.string().optional(),
  bloodType: z.string().min(1, "Blood Type is required!"),
  birthday: z.coerce.date("Birthday is required!"),
  sex: z.enum(SEXES, "Sex is required!"),
  subjects: z.array(z.string()).optional(), // subject ids
});

export type TeacherSchema = z.output<typeof teacherSchema>;
/** Form field values before zod coercion (z.coerce fields are unknown on the input side in zod 4). */
export type TeacherSchemaFormInput = z.input<typeof teacherSchema>;

export const studentSchema = z.object({
  id: z.coerce.number().optional(),
  username: z
    .string()
    .min(3, "Username must be at least 3 characters long!")
    .max(20, "Username must be at most 20 characters long!"),
  password: z
    .string()
    .min(8, "Password must be at least 8 characters long!")
    .optional()
    .or(z.literal("")),
  name: z.string().min(1, "First name is required!"),
  surname: z.string().min(1, "Last name is required!"),
  email: z.email("Invalid email address!")
    .optional()
    .or(z.literal("")),
  phone: z.string().optional(),
  address: z.string(),
  img: z.string().optional(),
  bloodType: z.string().min(1, "Blood Type is required!"),
  birthday: z.coerce.date("Birthday is required!"),
  sex: z.enum(SEXES, "Sex is required!"),
  gradeId: z.coerce.number().min(1, "Grade is required!"),
  classId: z.coerce.number().min(1, "Class is required!"),
  parentId: z.coerce.number("Parent Id is required!").min(1, "Parent Id is required!"),
});

export type StudentSchema = z.output<typeof studentSchema>;
/** Form field values before zod coercion (z.coerce fields are unknown on the input side in zod 4). */
export type StudentSchemaFormInput = z.input<typeof studentSchema>;

export const examSchema = z.object({
  id: z.coerce.number().optional(),
  title: z.string().min(1, "Title name is required!"),
  startTime: z.coerce.date("Start time is required!"),
  endTime: z.coerce.date("End time is required!"),
  lessonId: z.coerce.number("Lesson is required!"),
});

export type ExamSchema = z.output<typeof examSchema>;
/** Form field values before zod coercion (z.coerce fields are unknown on the input side in zod 4). */
export type ExamSchemaFormInput = z.input<typeof examSchema>;

// ------------------------------------------------ form values -> API request bodies

export const toSubjectInput = (v: SubjectSchema): SubjectInput => ({
  name: v.name,
  teacherIds: v.teachers.map(Number),
});

export const toClassInput = (v: ClassSchema): ClassInput => ({
  name: v.name,
  capacity: v.capacity,
  gradeId: v.gradeId,
  supervisorId: v.supervisorId ? Number(v.supervisorId) : null,
});

export const toTeacherInput = (v: TeacherSchema): TeacherInput => ({
  username: v.username,
  ...withPassword(v.password),
  name: v.name,
  surname: v.surname,
  email: v.email ?? "",
  phone: v.phone || null,
  address: v.address,
  img: v.img ?? "",
  bloodType: v.bloodType,
  sex: v.sex,
  birthday: toIsoDate(v.birthday),
  subjectIds: (v.subjects ?? []).map(Number),
});

export const toStudentInput = (v: StudentSchema): StudentInput => ({
  username: v.username,
  ...withPassword(v.password),
  name: v.name,
  surname: v.surname,
  email: v.email ?? "",
  phone: v.phone || null,
  address: v.address,
  img: v.img ?? "",
  bloodType: v.bloodType,
  sex: v.sex,
  birthday: toIsoDate(v.birthday),
  parentId: v.parentId,
  classId: v.classId,
});

export const toExamInput = (v: ExamSchema): ExamInput => ({
  title: v.title,
  startTime: v.startTime.toISOString(),
  endTime: v.endTime.toISOString(),
  lessonId: v.lessonId,
});

// ------------------------------------------------------------- v0.4: the other forms

const requiredId = (what: string) => z.coerce.number(`${what} is required!`).min(1, `${what} is required!`);
/** A select whose empty option means "none" (sent as null). */
const optionalId = z
  .union([z.literal(""), z.coerce.number()])
  .optional()
  .transform((v) => (v === "" || v === undefined ? null : v));

export const parentSchema = z.object({
  username: z
    .string()
    .min(3, "Username must be at least 3 characters long!")
    .max(20, "Username must be at most 20 characters long!"),
  password: z
    .string()
    .min(8, "Password must be at least 8 characters long!")
    .optional()
    .or(z.literal("")),
  name: z.string().min(1, "First name is required!"),
  surname: z.string().min(1, "Last name is required!"),
  email: z.email("Invalid email address!").optional().or(z.literal("")),
  phone: z.string().min(1, "Phone is required!"),
  address: z.string().min(1, "Address is required!"),
});
export type ParentSchema = z.output<typeof parentSchema>;
export type ParentSchemaFormInput = z.input<typeof parentSchema>;

const lessonFields = z.object({
  name: z.string().min(1, "Lesson name is required!"),
  day: z.enum(WEEKDAYS, "Day is required!"),
  startTime: z.string().min(1, "Start time is required!"),
  endTime: z.string().min(1, "End time is required!"),
  subjectId: requiredId("Subject"),
  classId: requiredId("Class"),
  teacherId: requiredId("Teacher"),
});
export type LessonSchema = z.output<typeof lessonFields>;
export type LessonSchemaFormInput = z.input<typeof lessonFields>;

/** The lesson form's rules, with the school's hours ("HH:MM") when they are known. */
export const lessonSchema = (opens?: string, closes?: string) =>
  lessonFields.superRefine((v, ctx) => {
    if (!opens || !closes) return;
    // "HH:MM" strings sort the same way as the times they stand for.
    for (const field of ["startTime", "endTime"] as const) {
      if (v[field] && (v[field] < opens || v[field] > closes)) {
        ctx.addIssue({
          code: "custom",
          path: [field],
          message: `Lessons must be within school hours (${opens}-${closes}).`,
        });
      }
    }
  });

export const assignmentSchema = z.object({
  title: z.string().min(1, "Title is required!"),
  startDate: z.coerce.date("Start date is required!"),
  dueDate: z.coerce.date("Due date is required!"),
  lessonId: requiredId("Lesson"),
});
export type AssignmentSchema = z.output<typeof assignmentSchema>;
export type AssignmentSchemaFormInput = z.input<typeof assignmentSchema>;

export const resultSchema = z
  .object({
    score: z.coerce.number("Score is required!").min(0).max(100, "Score is 0 to 100!"),
    examId: optionalId,
    assignmentId: optionalId,
    studentId: requiredId("Student"),
  })
  .refine((v) => (v.examId === null) !== (v.assignmentId === null), {
    message: "Pick an exam or an assignment (one of them).",
    path: ["examId"],
  });
export type ResultSchema = z.output<typeof resultSchema>;
export type ResultSchemaFormInput = z.input<typeof resultSchema>;

export const attendanceSchema = z.object({
  date: z.string().min(1, "Date is required!"),
  present: z.boolean(),
  studentId: requiredId("Student"),
  lessonId: requiredId("Lesson"),
});
export type AttendanceSchema = z.output<typeof attendanceSchema>;
export type AttendanceSchemaFormInput = z.input<typeof attendanceSchema>;

export const eventSchema = z.object({
  title: z.string().min(1, "Title is required!"),
  description: z.string().min(1, "Description is required!"),
  startTime: z.coerce.date("Start time is required!"),
  endTime: z.coerce.date("End time is required!"),
  classId: optionalId,
});
export type EventSchema = z.output<typeof eventSchema>;
export type EventSchemaFormInput = z.input<typeof eventSchema>;

export const announcementSchema = z.object({
  title: z.string().min(1, "Title is required!"),
  description: z.string().min(1, "Description is required!"),
  date: z.coerce.date("Date is required!"),
  classId: optionalId,
});
export type AnnouncementSchema = z.output<typeof announcementSchema>;
export type AnnouncementSchemaFormInput = z.input<typeof announcementSchema>;

export const toParentInput = (v: ParentSchema): ParentInput => ({
  username: v.username,
  ...withPassword(v.password),
  name: v.name,
  surname: v.surname,
  email: v.email ?? "",
  phone: v.phone,
  address: v.address,
});

export const toLessonInput = (v: LessonSchema): LessonInput => v;

export const toAssignmentInput = (v: AssignmentSchema): AssignmentInput => ({
  title: v.title,
  startDate: v.startDate.toISOString(),
  dueDate: v.dueDate.toISOString(),
  lessonId: v.lessonId,
});

export const toResultInput = (v: ResultSchema): ResultInput => v;
export const toAttendanceInput = (v: AttendanceSchema): AttendanceInput => v;

export const toEventInput = (v: EventSchema): EventInput => ({
  title: v.title,
  description: v.description,
  startTime: v.startTime.toISOString(),
  endTime: v.endTime.toISOString(),
  classId: v.classId,
});

export const toAnnouncementInput = (v: AnnouncementSchema): AnnouncementInput => ({
  title: v.title,
  description: v.description,
  date: v.date.toISOString(),
  classId: v.classId,
});
