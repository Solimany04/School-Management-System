"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import SelectField from "../SelectField";
import {
  attendanceSchema,
  AttendanceSchema,
  AttendanceSchemaFormInput,
  toAttendanceInput,
} from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";
import { lessonOptions, studentOptions, useClassStudents } from "./options";
import type { LookupLesson } from "@/lib/api/types";

const AttendanceForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<AttendanceSchemaFormInput, unknown, AttendanceSchema>({
    resolver: zodResolver(attendanceSchema),
    defaultValues: {
      present: data?.present ?? true,
      lessonId: data?.lessonId ?? "",
      studentId: data?.studentId ?? "",
    },
  });
  const { error, submit, pending } = useApiSubmit<AttendanceSchema>("Attendance", type, setOpen, (v) =>
    type === "create"
      ? api.attendance.create(toAttendanceInput(v))
      : api.attendance.update(data.id, toAttendanceInput(v)),
  );
  const lessons: LookupLesson[] = relatedData?.lessons ?? [];
  // Only the chosen lesson's class can attend it, so list just those students.
  const lessonId = Number(watch("lessonId"));
  const classId = lessons.find((l) => l.id === lessonId)?.classId;
  const { students, loading } = useClassStudents(classId);

  return (
    <FormShell title="attendance record" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)}>
      <InputField label="Date" name="date" type="date" defaultValue={data?.date} register={register} error={errors.date} />
      <SelectField
        label="Lesson"
        name="lessonId"
        register={register}
        emptyLabel="Choose a lesson"
        options={lessonOptions(lessons)}
        error={errors.lessonId}
      />
      <SelectField
        label="Student"
        name="studentId"
        register={register}
        emptyLabel={!classId ? "Choose a lesson first" : loading ? "Loading..." : "Choose a student"}
        options={studentOptions(students)}
        error={errors.studentId}
      />
      <label className="flex items-center gap-2 text-sm w-full md:w-1/4">
        <input type="checkbox" {...register("present")} />
        Present
      </label>
    </FormShell>
  );
};

export default AttendanceForm;
