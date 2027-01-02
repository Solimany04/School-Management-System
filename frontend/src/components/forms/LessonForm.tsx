"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import SelectField from "../SelectField";
import {
  lessonSchema,
  LessonSchema,
  LessonSchemaFormInput,
  toLessonInput,
} from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import type { SchoolWeek } from "@/lib/schoolWeek";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";

type Ref = { id: number; name: string; surname?: string };
const options = (rows: Ref[]) =>
  rows.map((r) => ({ value: r.id, label: r.surname ? `${r.name} ${r.surname}` : r.name }));
const title = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

const LessonForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const { workingDays, dayStartsAt, dayEndsAt }: SchoolWeek = relatedData.schoolWeek;
  // A lesson can sit on a day the school no longer works: then ask for a new day
  // instead of silently showing (and saving) the first one.
  const staleDay = Boolean(data?.day) && !workingDays.includes(data.day);
  const hours = { min: dayStartsAt, max: dayEndsAt };
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LessonSchemaFormInput, unknown, LessonSchema>({
    resolver: zodResolver(lessonSchema(dayStartsAt, dayEndsAt)),
  });
  const { error, submit, pending } = useApiSubmit<LessonSchema>("Lesson", type, setOpen, (v) =>
    type === "create"
      ? api.lessons.create(toLessonInput(v))
      : api.lessons.update(data.id, toLessonInput(v)),
  );
  const { subjects = [], classes = [], teachers = [] } = relatedData ?? {};

  return (
    <FormShell title="lesson" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)}
      // Show our own messages for times outside school hours, not the browser's tooltip.
      noValidate
    >
      <InputField label="Lesson name" name="name" defaultValue={data?.name} register={register} error={errors.name} />
      <SelectField
        label="Day"
        name="day"
        register={register}
        defaultValue={staleDay ? "" : (data?.day ?? workingDays[0])}
        emptyLabel={staleDay ? "Choose a day" : undefined}
        options={workingDays.map((d) => ({ value: d, label: title(d) }))}
        error={errors.day}
      />
      <InputField label="Start time" name="startTime" type="time" defaultValue={data?.startTime?.slice(0, 5)} inputProps={hours} register={register} error={errors.startTime} />
      <InputField label="End time" name="endTime" type="time" defaultValue={data?.endTime?.slice(0, 5)} inputProps={hours} register={register} error={errors.endTime} />
      <SelectField label="Subject" name="subjectId" register={register} defaultValue={data?.subjectId} emptyLabel="Choose a subject" options={options(subjects)} error={errors.subjectId} />
      <SelectField label="Class" name="classId" register={register} defaultValue={data?.classId} emptyLabel="Choose a class" options={options(classes)} error={errors.classId} />
      <SelectField label="Teacher" name="teacherId" register={register} defaultValue={data?.teacherId} emptyLabel="Choose a teacher" options={options(teachers)} error={errors.teacherId} />
    </FormShell>
  );
};

export default LessonForm;
