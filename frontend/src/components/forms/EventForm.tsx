"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import InputField from "../InputField";
import SelectField from "../SelectField";
import {
  eventSchema,
  EventSchema,
  EventSchemaFormInput,
  toEventInput,
} from "@/lib/formValidationSchemas";
import { api } from "@/lib/api";
import { toDateTimeLocal } from "@/lib/utils";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";

const EventForm = ({ type, data, setOpen, relatedData }: FormProps) => {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<EventSchemaFormInput, unknown, EventSchema>({
    resolver: zodResolver(eventSchema),
  });
  const { error, submit, pending } = useApiSubmit<EventSchema>("Event", type, setOpen, (v) =>
    type === "create"
      ? api.events.create(toEventInput(v))
      : api.events.update(data.id, toEventInput(v)),
  );
  const classes: { id: number; name: string }[] = relatedData?.classes ?? [];

  return (
    <FormShell title="event" type={type} error={error} pending={pending} onSubmit={handleSubmit(submit)}>
      <InputField label="Title" name="title" defaultValue={data?.title} register={register} error={errors.title} />
      <InputField label="Description" name="description" defaultValue={data?.description} register={register} error={errors.description} />
      <InputField label="Start time" name="startTime" type="datetime-local" defaultValue={toDateTimeLocal(data?.startTime)} register={register} error={errors.startTime} />
      <InputField label="End time" name="endTime" type="datetime-local" defaultValue={toDateTimeLocal(data?.endTime)} register={register} error={errors.endTime} />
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

export default EventForm;
