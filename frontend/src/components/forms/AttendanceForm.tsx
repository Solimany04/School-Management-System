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

type Person = { id: number; name: string; surname: string };

const AttendanceForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<AttendanceSchemaFormInput, unknown, AttendanceSchema>({
    resolver: zodResolver(attendanceSchema),
    defaultValues: { present: data?.present ?? true },
  });
  const { error, submit } = useApiSubmit<AttendanceSchema>("Attendance", type, setOpen, (v) =>
    type === "create"
      ? api.attendance.create(toAttendanceInput(v))
      : api.attendance.update(data.id, toAttendanceInput(v)),
  );
  const lessons: { id: number; name: string }[] = relatedData?.lessons ?? [];
  const students: Person[] = relatedData?.students ?? [];

  return (
    <FormShell title="attendance record" type={type} error={error} onSubmit={handleSubmit(submit)}>
      <InputField label="Date" name="date" type="date" defaultValue={data?.date} register={register} error={errors.date} />
      <SelectField
        label="Lesson"
        name="lessonId"
        register={register}
        defaultValue={data?.lessonId}
        emptyLabel="Choose a lesson"
        options={lessons.map((l) => ({ value: l.id, label: l.name }))}
        error={errors.lessonId}
      />
      <SelectField
        label="Student"
        name="studentId"
        register={register}
        defaultValue={data?.studentId}
        emptyLabel="Choose a student"
        options={students.map((s) => ({ value: s.id, label: `${s.name} ${s.surname}` }))}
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
