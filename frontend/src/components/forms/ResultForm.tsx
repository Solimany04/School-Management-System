"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import SelectField from "../SelectField";
import {
  resultSchema,
  ResultSchema,
  ResultSchemaFormInput,
  toResultInput,
} from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";

type Titled = { id: number; title: string };
type Person = { id: number; name: string; surname: string };

const ResultForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ResultSchemaFormInput, unknown, ResultSchema>({
    resolver: zodResolver(resultSchema),
  });
  const { error, submit } = useApiSubmit<ResultSchema>("Result", type, setOpen, (v) =>
    type === "create"
      ? api.results.create(toResultInput(v))
      : api.results.update(data.id, toResultInput(v)),
  );
  const exams: Titled[] = relatedData?.exams ?? [];
  const assignments: Titled[] = relatedData?.assignments ?? [];
  const students: Person[] = relatedData?.students ?? [];

  return (
    <FormShell title="result" type={type} error={error} onSubmit={handleSubmit(submit)}>
      <InputField label="Score (0-100)" name="score" type="number" defaultValue={data?.score?.toString()} register={register} error={errors.score} />
      <SelectField
        label="Student"
        name="studentId"
        register={register}
        defaultValue={data?.studentId}
        emptyLabel="Choose a student"
        options={students.map((s) => ({ value: s.id, label: `${s.name} ${s.surname}` }))}
        error={errors.studentId}
      />
      <SelectField
        label="Exam"
        name="examId"
        register={register}
        defaultValue={data?.examId}
        emptyLabel="None"
        options={exams.map((e) => ({ value: e.id, label: e.title }))}
        error={errors.examId}
      />
      <SelectField
        label="Assignment"
        name="assignmentId"
        register={register}
        defaultValue={data?.assignmentId}
        emptyLabel="None"
        options={assignments.map((a) => ({ value: a.id, label: a.title }))}
        error={errors.assignmentId}
      />
    </FormShell>
  );
};

export default ResultForm;
