import Link from "next/link";

// Shown for any URL no page matches, and when a page calls notFound()
// (for example a record that does not exist or that this role may not see).
export default function NotFound() {
  return (
    <div className="h-screen flex flex-col items-center justify-center gap-4 bg-[#F7F8FA] p-4 text-center">
      <h1 className="text-4xl font-bold text-gray-700">404</h1>
      <p className="text-gray-500">
        This page does not exist, or you don&apos;t have access to it.
      </p>
      <Link href="/" className="bg-blue-500 text-white rounded-md text-sm px-4 py-2">
        Back to your dashboard
      </Link>
    </div>
  );
}
