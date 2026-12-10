import { WEEKDAYS, type Weekday } from "@/lib/api/types";

/** The Sunday that starts the current school week (the school week is Sunday..Thursday). */
export const currentWeekSunday = (): Date => {
  const d = new Date();
  d.setDate(d.getDate() - d.getDay()); // getDay(): Sunday = 0
  d.setHours(0, 0, 0, 0);
  return d;
};

/** "09:30:00" on a given weekday of the current school week, as a Date. */
const atTime = (sunday: Date, day: Weekday, time: string): Date => {
  const [h, m, s] = time.split(":").map(Number);
  const d = new Date(sunday);
  d.setDate(sunday.getDate() + WEEKDAYS.indexOf(day));
  d.setHours(h, m, s || 0, 0);
  return d;
};

/** Weekly timetable slots placed on this week's dates, for the calendar. */
export const lessonsThisWeek = (
  lessons: { name: string; day: Weekday; startTime: string; endTime: string }[],
): { title: string; start: Date; end: Date }[] => {
  const sunday = currentWeekSunday();
  return lessons.map((l) => ({
    title: l.name,
    start: atTime(sunday, l.day, l.startTime),
    end: atTime(sunday, l.day, l.endTime),
  }));
};

/** Format an ISO date-time as the "YYYY-MM-DDTHH:mm" value <input type="datetime-local"> expects. */
export const toDateTimeLocal = (iso?: string): string | undefined => {
  if (!iso) return undefined;
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
};
