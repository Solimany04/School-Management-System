"use client";

import { formatApiError } from "@/lib/api";
import { useRouter } from "next/navigation";
import { Dispatch, ReactNode, SetStateAction, useState } from "react";
import { toast } from "react-toastify";

export type FormProps = {
  type: "create" | "update";
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  data?: any;
  setOpen: Dispatch<SetStateAction<boolean>>;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  relatedData?: any;
};

/**
 * Shared submit flow for the simple forms: call the API, toast, close,
 * refresh the server-rendered list, or show the API's validation errors.
 */
export const useApiSubmit = <T,>(
  label: string,
  type: FormProps["type"],
  setOpen: FormProps["setOpen"],
  save: (values: T) => Promise<unknown>,
) => {
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();
  const submit = async (values: T) => {
    setError(null);
    try {
      await save(values);
      toast(`${label} has been ${type === "create" ? "created" : "updated"}!`);
      setOpen(false);
      router.refresh();
    } catch (e) {
      setError(formatApiError(e));
    }
  };
  return { error, submit };
};

/** Title, field area, error line and submit button shared by every form. */
const FormShell = ({
  title,
  type,
  error,
  onSubmit,
  children,
  wrap = true,
  heading,
  submitLabel,
}: {
  /** Overrides "Create a new …" / "Update the …". */
  heading?: string;
  submitLabel?: string;
  title: string;
  /** false: children lay out their own sections (the account forms do). */
  wrap?: boolean;
  type: FormProps["type"];
  error: string | null;
  onSubmit: React.FormEventHandler<HTMLFormElement>;
  children: ReactNode;
}) => (
  <form className="flex flex-col gap-8" onSubmit={onSubmit}>
    <h1 className="text-xl font-semibold">
      {heading ?? (type === "create" ? `Create a new ${title}` : `Update the ${title}`)}
    </h1>
    {wrap ? <div className="flex justify-between flex-wrap gap-4">{children}</div> : children}
    {error && <span className="text-red-500">{error}</span>}
    <button className="bg-blue-400 text-white p-2 rounded-md">
      {submitLabel ?? (type === "create" ? "Create" : "Update")}
    </button>
  </form>
);

export default FormShell;
