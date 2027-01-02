import FormModal from "./FormModal";
import { api } from "@/lib/api";
import { getSchoolWeek } from "@/lib/schoolWeek";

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
      case "lesson":
        relatedData = {
          subjects: await api.lookups.subjects(),
          classes: await api.lookups.classes(),
          teachers: await api.lookups.teachers(),
          schoolWeek: await getSchoolWeek(),
        };
        break;
      case "assignment":
        relatedData = { lessons: await api.lookups.lessons() };
        break;
      case "result": {
        // Lists are scoped by the API: a teacher only gets their own exams and
        // assignments. The form loads the matching class's students itself.
        const [exams, assignments] = await Promise.all([
          api.exams.list({ pageSize: 100 }),
          api.assignments.list({ pageSize: 100 }),
        ]);
        relatedData = { exams: exams.items, assignments: assignments.items };
        break;
      }
      case "attendance":
        // Students are loaded by the form once a lesson (and so a class) is picked.
        relatedData = { lessons: await api.lookups.lessons() };
        break;
      case "event":
      case "announcement":
        relatedData = { classes: await api.lookups.classes() };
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
