"use client";

import { formatApiError } from "@/lib/api";
import { useRouter } from "next/navigation";
import { Dispatch, ReactNode, SetStateAction, useRef, useState } from "react";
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
  const [pending, setPending] = useState(false);
  // A ref, not just state: a fast double click fires twice before React re-renders
  // the disabled button, so the second call must see the flag synchronously.
  const inFlight = useRef(false);
  const router = useRouter();
  const submit = async (values: T) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(true);
    setError(null);
    try {
      await save(values);
      toast(`${label} has been ${type === "create" ? "created" : "updated"}!`);
      setOpen(false);
      router.refresh();
    } catch (e) {
      setError(formatApiError(e));
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  };
  return { error, submit, pending };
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
  pending = false,
  noValidate,
}: {
  /** Turns off the browser's own validation so only the form's messages show. */
  noValidate?: boolean;
  /** Disables the button and shows "Saving..." while the request runs. */
  pending?: boolean;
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
  <form className="flex flex-col gap-8" onSubmit={onSubmit} noValidate={noValidate}>
    <h1 className="text-xl font-semibold">
      {heading ?? (type === "create" ? `Create a new ${title}` : `Update the ${title}`)}
    </h1>
    {wrap ? <div className="flex justify-between flex-wrap gap-4">{children}</div> : children}
    {error && <span className="text-red-500">{error}</span>}
    <button
      disabled={pending}
      className="bg-blue-400 text-white p-2 rounded-md disabled:opacity-60 disabled:cursor-wait"
    >
      {pending ? "Saving..." : (submitLabel ?? (type === "create" ? "Create" : "Update"))}
    </button>
  </form>
);

export default FormShell;
