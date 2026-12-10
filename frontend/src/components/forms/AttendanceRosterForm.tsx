"use client";

import { api } from "@/lib/api";
import type { LookupLesson } from "@/lib/api/types";
import { useEffect, useMemo, useState } from "react";
import FormShell, { FormProps, useApiSubmit } from "./FormShell";
import { lessonOptions, useClassStudents } from "./options";

const DAYS = ["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY"];
const todayLocal = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const dayOf = (iso: string) => DAYS[new Date(`${iso}T12:00:00`).getDay()];
const titleCase = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

/**
 * Take attendance for a whole class at once: pick the lesson and date, everyone
 * starts as present, untick the absent students, save. Marks already saved for
 * that lesson and date are loaded first, so saving again corrects them.
 */
const AttendanceRosterForm = ({ setOpen, relatedData }: FormProps) => {
  const lessons: LookupLesson[] = relatedData?.lessons ?? [];
  const [lessonId, setLessonId] = useState<number | "">("");
  const [date, setDate] = useState(todayLocal);
  const lesson = lessons.find((l) => l.id === lessonId);
  const { students, loading } = useClassStudents(lesson?.classId);

  // Absent students per lesson+date. Absent is the exception, so we store that set.
  const key = `${lessonId}|${date}`;
  const [absentByKey, setAbsentByKey] = useState<Record<string, Set<number>>>({});
  const [savedKeys, setSavedKeys] = useState<Record<string, boolean>>({});
  useEffect(() => {
    if (!lessonId || !date || key in savedKeys) return;
    let cancelled = false;
    api.attendance
      .list({ pageSize: 100, filters: { lessonId, date } })
      .then((r) => {
        if (cancelled) return;
        const absent = new Set(r.items.filter((a) => !a.present).map((a) => a.studentId));
        setAbsentByKey((m) => ({ ...m, [key]: absent }));
        setSavedKeys((m) => ({ ...m, [key]: r.items.length > 0 }));
      })
      .catch(() => !cancelled && setSavedKeys((m) => ({ ...m, [key]: false })));
    return () => {
      cancelled = true;
    };
  }, [key, lessonId, date, savedKeys]);
  const absent = useMemo(() => absentByKey[key] ?? new Set<number>(), [absentByKey, key]);
  const setAbsent = (next: Set<number>) => setAbsentByKey((m) => ({ ...m, [key]: next }));
  const toggle = (id: number) => {
    const next = new Set(absent);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setAbsent(next);
  };

  const { error, submit, pending } = useApiSubmit<void>("Attendance", "create", setOpen, () =>
    api.markAttendance({
      lessonId: Number(lessonId),
      date,
      records: students.map((s) => ({ studentId: s.id, present: !absent.has(s.id) })),
    }),
  );
  const [localError, setLocalError] = useState<string | null>(null);
  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!lesson) return setLocalError("Choose a lesson.");
    if (!date) return setLocalError("Choose a date.");
    if (students.length === 0) return setLocalError("This class has no students.");
    setLocalError(null);
    submit();
  };

  const wrongDay = lesson && date && dayOf(date) !== lesson.day;

  return (
    <FormShell title="attendance" heading="Take attendance" submitLabel="Save attendance" type="create" error={localError ?? error} pending={pending} onSubmit={onSubmit} wrap={false}>
      <div className="flex flex-wrap gap-4">
        <div className="flex flex-col gap-2 w-full md:w-1/3">
          <label className="text-xs text-gray-500">Lesson</label>
          <select
            className="ring-[1.5px] ring-gray-300 p-2 rounded-md text-sm w-full"
            value={lessonId}
            onChange={(e) => setLessonId(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Choose a lesson</option>
            {lessonOptions(lessons).map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-2 w-full md:w-1/4">
          <label className="text-xs text-gray-500">Date</label>
          <input
            type="date"
            className="ring-[1.5px] ring-gray-300 p-2 rounded-md text-sm w-full"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </div>
      </div>
      {wrongDay && (
        <p className="text-xs text-amber-600">
          This lesson is on {titleCase(lesson.day)}, but {date} is a {titleCase(dayOf(date))}.
        </p>
      )}

      {lesson && (
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between text-sm">
            <span className="text-gray-500">
              {loading
                ? "Loading students..."
                : `${students.length - absent.size} present, ${absent.size} absent` +
                  (savedKeys[key] ? " (already taken, saving updates it)" : "")}
            </span>
            <div className="flex gap-2">
              <button type="button" className="text-xs px-2 py-1 rounded-md bg-AbduhSkyLight" onClick={() => setAbsent(new Set())}>
                All present
              </button>
              <button
                type="button"
                className="text-xs px-2 py-1 rounded-md bg-AbduhPurpleLight"
                onClick={() => setAbsent(new Set(students.map((s) => s.id)))}
              >
                All absent
              </button>
            </div>
          </div>
          <ul className="max-h-80 overflow-y-auto divide-y divide-gray-100 ring-1 ring-gray-200 rounded-md">
            {students.map((s) => {
              const isAbsent = absent.has(s.id);
              return (
                <li key={s.id}>
                  <label className="flex items-center justify-between px-3 py-2 text-sm cursor-pointer hover:bg-slate-50">
                    <span>
                      {s.name} {s.surname}
                    </span>
                    <span className="flex items-center gap-2">
                      <span className={isAbsent ? "text-red-500" : "text-green-600"}>
                        {isAbsent ? "Absent" : "Present"}
                      </span>
                      <input type="checkbox" checked={!isAbsent} onChange={() => toggle(s.id)} />
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </FormShell>
  );
};

export default AttendanceRosterForm;
