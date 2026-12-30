import LogoutLink from "@/components/LogoutLink";
import { requireUser } from "@/lib/auth";
import { redirect } from "next/navigation";

// Where a platform admin lands. They belong to no school, so there is no dashboard for them.
const PlatformPage = async () => {
  const { role } = await requireUser();
  if (role !== "platform") redirect("/");

  return (
    <div className="h-screen flex items-center justify-center bg-AbduhSkyLight">
      <div className="bg-white p-12 rounded-md shadow-2xl flex flex-col items-center gap-4 text-center">
        <h1 className="text-xl font-bold">Platform admin</h1>
        <p className="text-sm text-gray-500">Platform tools are in the API docs for now.</p>
        {/* A plain link: the docs are served by Django, not by a Next.js page. */}
        <a href="/api/docs/" className="bg-blue-500 text-white rounded-md text-sm px-4 py-2">
          Open the API docs
        </a>
        <LogoutLink icon="/logout.png" label="Sign out" alwaysShowLabel />
      </div>
    </div>
  );
};

export default PlatformPage;
