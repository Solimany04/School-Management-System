"use client";

/**
 * A react-big-calendar view for the school week: only the days the school works.
 * The built-in "work_week" view is hard-wired to Monday..Friday, so this mirrors it
 * with the days passed in (Date.getDay() numbers, 0 = Sunday).
 */
import { Component } from "react";
import { DateLocalizer, NavigateAction, TitleOptions } from "react-big-calendar";
// Internal modules of react-big-calendar (typed in src/types/react-big-calendar-internals.d.ts).
import Week from "react-big-calendar/lib/Week";
import TimeGrid from "react-big-calendar/lib/TimeGrid";

type RangeOptions = { localizer: DateLocalizer };

type ViewProps = { date: Date; localizer: DateLocalizer } & Record<string, unknown>;

/** Builds the view class; react-big-calendar reads `range`, `navigate` and `title` off it. */
const schoolWeekView = (days: number[]) => {
  const range = (date: Date, options: RangeOptions): Date[] =>
    Week.range(date, options).filter((d: Date) => days.includes(d.getDay()));

  return class SchoolWeekView extends Component<ViewProps> {
    static range = range;
    static navigate = (date: Date, action: NavigateAction, options: RangeOptions) =>
      Week.navigate(date, action, options);
    static title = (date: Date, { localizer }: TitleOptions & RangeOptions) => {
      const [start, ...rest] = range(date, { localizer });
      return localizer.format({ start, end: rest.pop() ?? start }, "dayRangeHeaderFormat");
    };

    render() {
      const { date, localizer, ...props } = this.props;
      return (
        <TimeGrid
          {...props}
          localizer={localizer}
          range={range(date, { localizer })}
          eventOffset={15}
        />
      );
    }
  };
};

export default schoolWeekView;
