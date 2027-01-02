import { api, ApiError } from "@/lib/api";
import type { Weekday } from "@/lib/api/types";

/** The part of the school settings that the lesson form and the timetable need. */
export type SchoolWeek = {
  workingDays: Weekday[];
  /** "HH:MM"; unknown when the settings could not be loaded. */
  dayStartsAt?: string;
  dayEndsAt?: string;
};

const FALLBACK: SchoolWeek = {
  workingDays: ["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY"],
};

/** The school's week, or Sunday..Thursday with no time limits if the request fails. */
export async function getSchoolWeek(): Promise<SchoolWeek> {
  try {
    const { settings } = await api.getSchool();
    return {
      workingDays: settings.workingDays,
      dayStartsAt: settings.dayStartsAt.slice(0, 5),
      dayEndsAt: settings.dayEndsAt.slice(0, 5),
    };
  } catch (e) {
    // ApiError: the API refused. TypeError: it could not be reached. Anything else is a bug
    // (or Next.js control flow) and must not be swallowed.
    if (e instanceof ApiError || e instanceof TypeError) return FALLBACK;
    throw e;
  }
}
