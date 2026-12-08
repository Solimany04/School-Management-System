import { z } from "zod";
import { SEXES } from "@/lib/api/types";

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
  id: z.string().optional(),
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
  id: z.string().optional(),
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
  parentId: z.string().min(1, "Parent Id is required!"),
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
