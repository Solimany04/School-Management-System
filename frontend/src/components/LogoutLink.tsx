"use client";

import { api } from "@/lib/api";
import Image from "next/image";
import { useRouter } from "next/navigation";

const LogoutLink = ({
  icon,
  label,
  alwaysShowLabel = false,
}: {
  icon: string;
  label: string;
  /** The sidebar hides the text on small screens; other pages can keep it. */
  alwaysShowLabel?: boolean;
}) => {
  const router = useRouter();

  const logout = async () => {
    await api.auth.logout();
    router.push("/sign-in");
    router.refresh();
  };

  return (
    <button
      onClick={logout}
      className="flex items-center justify-center lg:justify-start gap-4 text-gray-500 py-2 md:px-2 rounded-md hover:bg-AbduhSkyLight"
    >
      <Image src={icon} alt="" width={20} height={20} />
      <span className={alwaysShowLabel ? "block" : "hidden lg:block"}>{label}</span>
    </button>
  );
};

export default LogoutLink;
