import FormModal from "./FormModal";
import { api } from "@/lib/api";

export type FormContainerProps = {
  table:
    | "teacher"
    | "student"
    | "parent"
    | "subject"
    | "class"
    | "lesson"
    | "exam"
    | "assignment"
    | "result"
    | "attendance"
    | "event"
    | "announcement";
  type: "create" | "update" | "delete";
  data?: any;
  id?: number | string;
};

const FormContainer = async ({ table, type, data, id }: FormContainerProps) => {
  let relatedData = {};

  if (type !== "delete") {
    switch (table) {
      case "subject":
        relatedData = { teachers: await api.lookups.teachers() };
        break;
      case "class":
        relatedData = {
          teachers: await api.lookups.teachers(),
          grades: await api.lookups.grades(),
        };
        break;
      case "teacher":
        relatedData = { subjects: await api.lookups.subjects() };
        break;
      case "student":
        relatedData = {
          classes: await api.lookups.classes(),
          grades: await api.lookups.grades(),
        };
        break;
      case "exam":
        // Teachers only get their own lessons; the API scopes by current user.
        relatedData = { lessons: await api.lookups.lessons() };
        break;
      default:
        break;
    }
  }

  return (
    <div className="">
      <FormModal
        table={table}
        type={type}
        data={data}
        id={id}
        relatedData={relatedData}
      />
    </div>
  );
};

export default FormContainer;
