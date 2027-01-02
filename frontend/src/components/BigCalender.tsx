"use client";

import { Calendar, momentLocalizer, View, Views } from "react-big-calendar";
import moment from "moment";
import "react-big-calendar/lib/css/react-big-calendar.css";
import { useMemo, useState } from "react";
import schoolWeekView from "./SchoolWeekView";

const localizer = momentLocalizer(moment);

/** "07:30" as a Date; the calendar only reads the time of day. */
const timeOfDay = (time: string) => {
  const [hours, minutes] = time.split(":").map(Number);
  return new Date(2025, 0, 1, hours, minutes);
};

const BigCalendar = ({
  data,
  days,
  opens,
  closes,
}: {
  data: { title: string; start: Date; end: Date }[];
  /** Days shown in the week view, as Date.getDay() numbers (0 = Sunday). */
  days: number[];
  /** First and last time shown, "HH:MM". */
  opens: string;
  closes: string;
}) => {
  // Keep the same view component between renders, or the grid would be rebuilt each time.
  const dayKey = days.join();
  const weekView = useMemo(() => schoolWeekView(dayKey.split(",").map(Number)), [dayKey]);
  const [view, setView] = useState<View>(Views.WEEK);

  const handleOnChangeView = (selectedView: View) => {
    setView(selectedView);
  };

  return (
    <Calendar
      localizer={localizer}
      events={data}
      startAccessor="start"
      endAccessor="end"
      // The "week" slot shows the school's days instead of all seven.
      views={{ week: weekView, day: true }}
      messages={{ week: "School week" }}
      view={view}
      style={{ height: "98%" }}
      onView={handleOnChangeView}
      min={timeOfDay(opens)}
      max={timeOfDay(closes)}
    />
  );
};

export default BigCalendar;
