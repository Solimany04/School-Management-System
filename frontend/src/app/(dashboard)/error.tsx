"use client";

import { useEffect } from "react";

// Error boundary for every dashboard page: an unexpected failure (API down, a bug) shows
// this inside the layout instead of a blank screen. Details go to the console, not the user.
export default function DashboardError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="flex-1 flex flex-col items-center justify-center gap-4 p-4 text-center">
      <h2 className="text-xl font-semibold text-gray-700">Something went wrong</h2>
      <p className="text-sm text-gray-500">
        The page could not be loaded. Try again in a moment.
      </p>
      <button
        type="button"
        onClick={reset}
        className="bg-blue-500 text-white rounded-md text-sm px-4 py-2"
      >
        Try again
      </button>
    </div>
  );
}
