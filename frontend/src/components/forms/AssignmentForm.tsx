"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import SelectField from "../SelectField";
import {
  assignmentSchema,
  AssignmentSchema,
  AssignmentSchemaFormInput,
  toAssignmentInput,
} from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import { toDateTimeLocal } from "@/lib/utils";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";
import { lessonOptions } from "./options";
import type { LookupLesson } from "@/lib/api/types";

const AssignmentForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<AssignmentSchemaFormInput, unknown, AssignmentSchema>({
    resolver: zodResolver(assignmentSchema),
  });
  const { error, submit, pending } = useApiSubmit<AssignmentSchema>("Assignment", type, setOpen, (v) =>
    type === "create"
      ? api.assignments.create(toAssignmentInput(v))
      : api.assignments.update(data.id, toAssignmentInput(v)),
  );
  const lessons: LookupLesson[] = relatedData?.lessons ?? [];

  return (
    <FormShell title="assignment" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)}>
      <InputField label="Title" name="title" defaultValue={data?.title} register={register} error={errors.title} />
      <InputField label="Start date" name="startDate" type="datetime-local" defaultValue={toDateTimeLocal(data?.startDate)} register={register} error={errors.startDate} />
      <InputField label="Due date" name="dueDate" type="datetime-local" defaultValue={toDateTimeLocal(data?.dueDate)} register={register} error={errors.dueDate} />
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

export default AssignmentForm;
