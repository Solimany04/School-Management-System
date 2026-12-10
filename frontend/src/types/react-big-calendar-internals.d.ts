// react-big-calendar ships these modules without type declarations. We only use them to
// build the Sunday..Thursday school-week view (src/components/SchoolWeekView.tsx).
declare module "react-big-calendar/lib/Week" {
  import type { DateLocalizer, NavigateAction } from "react-big-calendar";
  const Week: {
    range(date: Date, options: { localizer: DateLocalizer }): Date[];
    navigate(date: Date, action: NavigateAction, options: { localizer: DateLocalizer }): Date;
  };
  export default Week;
}

declare module "react-big-calendar/lib/TimeGrid" {
  import type { ComponentType } from "react";
  const TimeGrid: ComponentType<Record<string, unknown>>;
  export default TimeGrid;
}
