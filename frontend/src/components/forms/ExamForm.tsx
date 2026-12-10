"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import SelectField from "../SelectField";
import { examSchema, ExamSchema, ExamSchemaFormInput, toExamInput } from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import type { LookupLesson } from "@/lib/api/types";
import { toDateTimeLocal } from "@/lib/utils";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";
import { lessonOptions } from "./options";

const ExamForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ExamSchemaFormInput, unknown, ExamSchema>({
    resolver: zodResolver(examSchema),
  });
  const { error, submit, pending } = useApiSubmit<ExamSchema>("Exam", type, setOpen, (v) =>
    type === "create" ? api.exams.create(toExamInput(v)) : api.exams.update(data.id, toExamInput(v)),
  );
  // Teachers only get their own lessons; the API scopes the lookup by user.
  const lessons: LookupLesson[] = relatedData?.lessons ?? [];

  return (
    <FormShell title="exam" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)}>
      <InputField label="Exam title" name="title" defaultValue={data?.title} register={register} error={errors.title} />
      <InputField label="Start Date" name="startTime" type="datetime-local" defaultValue={toDateTimeLocal(data?.startTime)} register={register} error={errors.startTime} />
      <InputField label="End Date" name="endTime" type="datetime-local" defaultValue={toDateTimeLocal(data?.endTime)} register={register} error={errors.endTime} />
      <SelectField
        label="Lesson"
        name="lessonId"
        register={register}
        defaultValue={data?.lessonId}
        emptyLabel="Choose a lesson"
        options={lessonOptions(lessons)}
        error={errors.lessonId}
      />
    </FormShell>
  );
};

export default ExamForm;
