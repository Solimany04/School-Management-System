"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import {
  parentSchema,
  ParentSchema,
  ParentSchemaFormInput,
  toParentInput,
} from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";

const ParentForm = ({ type, data, setOpen }: FormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ParentSchemaFormInput, unknown, ParentSchema>({
    resolver: zodResolver(parentSchema),
  });
  const { error, submit, pending } = useApiSubmit<ParentSchema>("Parent", type, setOpen, (v) =>
    type === "create"
      ? api.parents.create(toParentInput(v))
      : api.parents.update(data.id, toParentInput(v)),
  );

  return (
    <FormShell title="parent" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)}>
      <InputField label="Username" name="username" defaultValue={data?.username} register={register} error={errors.username} />
      <InputField label="Email" name="email" defaultValue={data?.email} register={register} error={errors.email} />
      <InputField
        label={type === "create" ? "Password" : "New password (optional)"}
        name="password"
        type="password"
        register={register}
        error={errors.password}
      />
      <InputField label="First Name" name="name" defaultValue={data?.name} register={register} error={errors.name} />
      <InputField label="Last Name" name="surname" defaultValue={data?.surname} register={register} error={errors.surname} />
      <InputField label="Phone" name="phone" defaultValue={data?.phone} register={register} error={errors.phone} />
      <InputField label="Address" name="address" defaultValue={data?.address} register={register} error={errors.address} />
    </FormShell>
  );
};

export default ParentForm;
