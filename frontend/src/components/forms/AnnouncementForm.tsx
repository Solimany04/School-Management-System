"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import SelectField from "../SelectField";
import {
  announcementSchema,
  AnnouncementSchema,
  AnnouncementSchemaFormInput,
  toAnnouncementInput,
} from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import { toDateTimeLocal } from "@/lib/utils";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";

const AnnouncementForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<AnnouncementSchemaFormInput, unknown, AnnouncementSchema>({
    resolver: zodResolver(announcementSchema),
  });
  const { error, submit, pending } = useApiSubmit<AnnouncementSchema>("Announcement", type, setOpen, (v) =>
    type === "create"
      ? api.announcements.create(toAnnouncementInput(v))
      : api.announcements.update(data.id, toAnnouncementInput(v)),
  );
  const classes: { id: number; name: string }[] = relatedData?.classes ?? [];

  return (
    <FormShell title="announcement" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)}>
      <InputField label="Title" name="title" defaultValue={data?.title} register={register} error={errors.title} />
      <InputField label="Description" name="description" defaultValue={data?.description} register={register} error={errors.description} />
      <InputField label="Date" name="date" type="datetime-local" defaultValue={toDateTimeLocal(data?.date)} register={register} error={errors.date} />
      <SelectField
        label="Class"
        name="classId"
        register={register}
        defaultValue={data?.classId}
        emptyLabel="School-wide"
        options={classes.map((c) => ({ value: c.id, label: c.name }))}
        error={errors.classId}
      />
    </FormShell>
  );
};

export default AnnouncementForm;
