"use client";

import { api } from "@/lib/api";
import type { LookupLesson } from "@/lib/api/types";
import { useEffect, useState } from "react";

const dayShort = (day: string) => day.charAt(0) + day.slice(1, 3).toLowerCase();

/** "Mathematics 6A · Sun 08:00": the same lesson name repeats across the week. */
export const lessonOptions = (lessons: LookupLesson[]) =>
  lessons.map((l) => ({ value: l.id, label: `${l.name} · ${dayShort(l.day)} ${l.startTime}` }));

type StudentOption = { id: number; name: string; surname: string };

/**
 * Students of one class, loaded when the class is known (from the chosen
 * lesson, exam or assignment). The API scopes the list to the current user.
 */
export const useClassStudents = (classId: number | null | undefined) => {
  // Remember which class the loaded list belongs to, so a stale list is never shown.
  const [loaded, setLoaded] = useState<{ classId: number; students: StudentOption[] } | null>(
    null,
  );
  useEffect(() => {
    if (!classId) return;
    let cancelled = false;
    const byName = (a: StudentOption, b: StudentOption) =>
      `${a.name} ${a.surname}`.localeCompare(`${b.name} ${b.surname}`);
    api.students
      .list({ pageSize: 100, filters: { classId } })
      .then((r) => !cancelled && setLoaded({ classId, students: [...r.items].sort(byName) }))
      .catch(() => !cancelled && setLoaded({ classId, students: [] }));
    return () => {
      cancelled = true;
    };
  }, [classId]);
  const current = classId && loaded?.classId === classId ? loaded.students : null;
  return { students: current ?? [], loading: Boolean(classId) && current === null };
};

export const studentOptions = (students: StudentOption[]) =>
  students.map((s) => ({ value: s.id, label: `${s.name} ${s.surname}` }));
