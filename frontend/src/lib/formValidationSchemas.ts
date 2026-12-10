import { z } from "zod";
import { SEXES } from "@/lib/api/types";
import type {
  ClassInput,
  ExamInput,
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
