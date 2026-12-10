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
import { studentOptions, useClassStudents } from "./options";

type Titled = { id: number; title: string; lesson: { class: { id: number } } };

const ResultForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<ResultSchemaFormInput, unknown, ResultSchema>({
    resolver: zodResolver(resultSchema),
    defaultValues: {
      examId: data?.examId ?? "",
      assignmentId: data?.assignmentId ?? "",
      studentId: data?.studentId ?? "",
    },
  });
  const { error, submit, pending } = useApiSubmit<ResultSchema>("Result", type, setOpen, (v) =>
    type === "create"
      ? api.results.create(toResultInput(v))
      : api.results.update(data.id, toResultInput(v)),
  );
  const exams: Titled[] = relatedData?.exams ?? [];
  const assignments: Titled[] = relatedData?.assignments ?? [];
  // The student must be in the class of the chosen exam or assignment.
  const examId = Number(watch("examId"));
  const assignmentId = Number(watch("assignmentId"));
  const classId = (
    exams.find((e) => e.id === examId) ?? assignments.find((a) => a.id === assignmentId)
  )?.lesson.class.id;
  const { students, loading } = useClassStudents(classId);

  return (
    <FormShell title="result" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)}>
      <InputField label="Score (0-100)" name="score" type="number" defaultValue={data?.score?.toString()} register={register} error={errors.score} />
      <SelectField
        label="Student"
        name="studentId"
        register={register}
        emptyLabel={
          !classId ? "Choose an exam or assignment first" : loading ? "Loading..." : "Choose a student"
        }
        options={studentOptions(students)}
        error={errors.studentId}
      />
      <SelectField
        label="Exam"
        name="examId"
        register={register}
        emptyLabel="None"
        options={exams.map((e) => ({ value: e.id, label: e.title }))}
        error={errors.examId}
      />
      <SelectField
        label="Assignment"
        name="assignmentId"
        register={register}
        emptyLabel="None"
        options={assignments.map((a) => ({ value: a.id, label: a.title }))}
        error={errors.assignmentId}
      />
    </FormShell>
  );
};

export default ResultForm;
