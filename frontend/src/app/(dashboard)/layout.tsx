import Link from "next/link";
import Image from "next/image";
import {Variables} from "../variables";
import Menu from "@/components/Menu";
import Navbar from "@/components/Navbar";
import { requireUser } from "@/lib/auth";
import { redirect } from "next/navigation";

export default async function DashboardLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  // Every dashboard page needs a school, which a platform admin does not have.
  const { role } = await requireUser();
  if (role === "platform") redirect("/platform");

  return (
    <div className="h-screen flex">
      {/* Left */}
      <div className="w-[14%] md:w-[8%] lg:w-[16%] xl:w-[14%] p-4">
        <Link href='/' className="flex items-center justify-center lg:justify-start gap-2">
        <Image src={Variables.LogoPath} alt="logo" width={32} height={32}/>
        <span className="hidden lg:block font-bold">{Variables.SchoolName}</span>
        </Link>
        <Menu/>
      </div>
      {/* right */}
      <div className="w-[86%] md:w-[92%] lg:w-[84%] xl:w-[86%] bg-[#F7F8FA] overflow-scroll flex flex-col">
        <Navbar/>
        {children}
      </div>
    </div>
  );
}
