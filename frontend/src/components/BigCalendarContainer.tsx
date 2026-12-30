import { api } from "@/lib/api";
import BigCalendar from "./BigCalender";
import { lessonsThisWeek } from "@/lib/utils";
import { getSchoolWeek } from "@/lib/schoolWeek";
import { WEEKDAYS } from "@/lib/api/types";

const BigCalendarContainer = async ({
  type,
  id,
}: {
  type: "teacherId" | "classId";
  id: number;
}) => {
  // A class or teacher has at most a few dozen weekly slots; 100 is the API's page cap.
  const [{ items: lessons }, week] = await Promise.all([
    api.lessons.list({ pageSize: 100, filters: { [type]: id } }),
    getSchoolWeek(),
  ]);

  // A school can drop a day or shorten its hours and keep the older lessons, so the
  // calendar widens to fit them instead of hiding them.
  const shownDays = WEEKDAYS.flatMap((day, index) =>
    week.workingDays.includes(day) || lessons.some((l) => l.day === day) ? [index] : [],
  );
  const opens = [week.dayStartsAt ?? "08:00", ...lessons.map((l) => l.startTime.slice(0, 5))];
  const closes = [week.dayEndsAt ?? "17:00", ...lessons.map((l) => l.endTime.slice(0, 5))];

  return (
    <div className="">
      <BigCalendar
        data={lessonsThisWeek(lessons)}
        days={shownDays}
        opens={opens.sort()[0]}
        closes={closes.sort()[closes.length - 1]}
      />
    </div>
  );
};

export default BigCalendarContainer;
