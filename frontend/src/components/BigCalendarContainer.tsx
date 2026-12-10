import { api } from "@/lib/api";
import BigCalendar from "./BigCalender";
import { lessonsThisWeek } from "@/lib/utils";

const BigCalendarContainer = async ({
  type,
  id,
}: {
  type: "teacherId" | "classId";
  id: number;
}) => {
  // A class or teacher has at most a few dozen weekly slots; 100 is the API's page cap.
  const { items: lessons } = await api.lessons.list({
    pageSize: 100,
    filters: { [type]: id },
  });

  return (
    <div className="">
      <BigCalendar data={lessonsThisWeek(lessons)} />
    </div>
  );
};

export default BigCalendarContainer;
