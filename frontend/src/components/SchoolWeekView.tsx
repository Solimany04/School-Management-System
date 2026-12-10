"use client";

/**
 * A react-big-calendar view for the school week, Sunday to Thursday.
 * The built-in "work_week" view is hard-wired to Monday..Friday, so this mirrors it
 * with a different range: the Week view's days minus Friday (5) and Saturday (6).
 */
import { Component } from "react";
import { DateLocalizer, NavigateAction, TitleOptions } from "react-big-calendar";
// Internal modules of react-big-calendar (typed in src/types/react-big-calendar-internals.d.ts).
import Week from "react-big-calendar/lib/Week";
import TimeGrid from "react-big-calendar/lib/TimeGrid";

type RangeOptions = { localizer: DateLocalizer };

const schoolWeekRange = (date: Date, options: RangeOptions): Date[] =>
  Week.range(date, options).filter((d: Date) => d.getDay() <= 4);

class SchoolWeekView extends Component<
  { date: Date; localizer: DateLocalizer } & Record<string, unknown>
> {
  static range = schoolWeekRange;
  static navigate = (date: Date, action: NavigateAction, options: RangeOptions) =>
    Week.navigate(date, action, options);
  static title = (date: Date, { localizer }: TitleOptions & RangeOptions) => {
    const [start, ...rest] = schoolWeekRange(date, { localizer });
    return localizer.format({ start, end: rest.pop() ?? start }, "dayRangeHeaderFormat");
  };

  render() {
    const { date, localizer, ...props } = this.props;
    return (
      <TimeGrid
        {...props}
        localizer={localizer}
        range={schoolWeekRange(date, { localizer })}
        eventOffset={15}
      />
    );
  }
}

export default SchoolWeekView;
