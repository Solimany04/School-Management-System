import { requireUser } from "@/lib/auth";
import { api } from "@/lib/api";
import { redirect } from "next/navigation";

// Home sends each user to the dashboard for their role.
const Homepage = async () => {
  const user = await requireUser();
  redirect(`/${user.role}`);
};

export default Homepage;
