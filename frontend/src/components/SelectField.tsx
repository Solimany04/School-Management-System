import { FieldError, FieldErrorsImpl, Merge } from "react-hook-form";

type Option = { value: string | number; label: string };

type SelectFieldProps = {
  label: string;
  name: string;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  register: any;
  options: Option[];
  defaultValue?: string | number | null;
  /** Adds an empty first option (e.g. "School-wide") that submits "". */
  emptyLabel?: string;
  error?: FieldError | Merge<FieldError, FieldErrorsImpl>;
};

/** A labelled <select> wired to react-hook-form, styled like InputField. */
const SelectField = ({
  label,
  name,
  register,
  options,
  defaultValue,
  emptyLabel,
  error,
}: SelectFieldProps) => (
  <div className="flex flex-col gap-2 w-full md:w-1/4">
    <label className="text-xs text-gray-500">{label}</label>
    <select
      className="ring-[1.5px] ring-gray-300 p-2 rounded-md text-sm w-full"
      {...register(name)}
      defaultValue={defaultValue ?? ""}
    >
      {emptyLabel !== undefined && <option value="">{emptyLabel}</option>}
      {options.map((o) => (
        <option value={o.value} key={o.value}>
          {o.label}
        </option>
      ))}
    </select>
    {error?.message && <p className="text-xs text-red-400">{error.message.toString()}</p>}
  </div>
);

export default SelectField;
