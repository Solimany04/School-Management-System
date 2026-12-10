"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import { subjectSchema, SubjectSchema, SubjectSchemaFormInput, toSubjectInput } from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";

const SubjectForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SubjectSchemaFormInput, unknown, SubjectSchema>({
    resolver: zodResolver(subjectSchema),
  });

  const { error, submit, pending } = useApiSubmit<SubjectSchema>("Subject", type, setOpen, (v) =>
    type === "create"
      ? api.subjects.create(toSubjectInput(v))
      : api.subjects.update(data.id, toSubjectInput(v)),
  );

  const { teachers } = relatedData;

  return (
    <FormShell title="subject" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)} wrap={false}>

      <div className="flex justify-between flex-wrap gap-4">
        <InputField
          label="Subject name"
          name="name"
          defaultValue={data?.name}
          register={register}
          error={errors?.name}
        />
        {data && (
          <InputField
            label="Id"
            name="id"
            defaultValue={data?.id}
            register={register}
            error={errors?.id}
            hidden
          />
        )}
        <div className="flex flex-col gap-2 w-full md:w-1/4">
          <label className="text-xs text-gray-500">Teachers</label>
          <select
            multiple
            className="ring-[1.5px] ring-gray-300 p-2 rounded-md text-sm w-full"
            {...register("teachers")}
            defaultValue={data?.teachers?.map((t: { id: string }) => t.id)}
          >
            {teachers.map(
              (teacher: { id: string; name: string; surname: string }) => (
                <option value={teacher.id} key={teacher.id}>
                  {teacher.name + " " + teacher.surname}
                </option>
              )
            )}
          </select>
          {errors.teachers?.message && (
            <p className="text-xs text-red-400">
              {errors.teachers.message.toString()}
            </p>
          )}
        </div>
      </div>
    </FormShell>
  );
};

export default SubjectForm;
