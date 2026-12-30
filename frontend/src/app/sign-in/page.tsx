"use client";

import { api } from "@/lib/api";
import { Variables } from "@/app/variables";
import { zodResolver } from "@hookform/resolvers/zod";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

const loginSchema = z.object({
  username: z.string().min(1, "Username is required!"),
  password: z.string().min(1, "Password is required!"),
});

type LoginSchema = z.infer<typeof loginSchema>;

// One-click demo logins. The password is public on purpose (it is printed on this page) and
// the demo database is wiped and reseeded every night, so visitors can't break it for long.
const DEMO_PASSWORD = process.env.NEXT_PUBLIC_DEMO_PASSWORD;
const DEMO_LOGINS = [
  { role: "Admin (School A)", username: "admin1" },
  { role: "Admin (School B)", username: "admin2" },
  { role: "Teacher (both schools)", username: "teacher1" },
  { role: "Parent (both schools)", username: "parent1" },
  { role: "Student", username: "student1" },
  { role: "Platform admin", username: "platform1" },
] as const;
const DEMO_USERNAMES = DEMO_LOGINS.map(({ username }) => username).join(", ");

const LoginPage = () => {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginSchema>({ resolver: zodResolver(loginSchema) });

  const [demoBusy, setDemoBusy] = useState(false);

  const signIn = async (username: string, password: string) => {
    setError(null);
    const result = await api.auth.login(username, password);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    router.push(`/${result.user.role}`);
    router.refresh();
  };

  const onSubmit = handleSubmit(({ username, password }) =>
    signIn(username, password),
  );

  const tryDemo = async (username: string) => {
    if (!DEMO_PASSWORD || demoBusy) return;
    setDemoBusy(true);
    try {
      await signIn(username, DEMO_PASSWORD);
    } finally {
      setDemoBusy(false);
    }
  };

  return (
    <div className="h-screen flex items-center justify-center bg-AbduhSkyLight">
      <form
        onSubmit={onSubmit}
        className="bg-white p-12 rounded-md shadow-2xl flex flex-col gap-2"
      >
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Image src={Variables.LogoPath} alt="" width={24} height={24} />
          {Variables.SchoolName}
        </h1>
        <h2 className="text-gray-400">Sign in to your account</h2>
        {error && <p className="text-sm text-red-400">{error}</p>}
        <div className="flex flex-col gap-2">
          <label className="text-xs text-gray-500">Username</label>
          <input
            type="text"
            {...register("username")}
            className="p-2 rounded-md ring-1 ring-gray-300"
          />
          {errors.username?.message && (
            <p className="text-xs text-red-400">{errors.username.message}</p>
          )}
        </div>
        <div className="flex flex-col gap-2">
          <label className="text-xs text-gray-500">Password</label>
          <input
            type="password"
            {...register("password")}
            className="p-2 rounded-md ring-1 ring-gray-300"
          />
          {errors.password?.message && (
            <p className="text-xs text-red-400">{errors.password.message}</p>
          )}
        </div>
        <button
          type="submit"
          disabled={isSubmitting}
          className="bg-blue-500 text-white my-1 rounded-md text-sm p-[10px] disabled:opacity-50"
        >
          Sign In
        </button>
        {DEMO_PASSWORD ? (
          <div className="flex flex-col gap-2 mt-2">
            <p className="text-xs text-gray-400">
              Or try the demo as (data resets every night):
            </p>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_LOGINS.map(({ role, username }) => (
                <button
                  key={username}
                  type="button"
                  onClick={() => tryDemo(username)}
                  disabled={isSubmitting || demoBusy}
                  className="text-xs rounded-md p-2 ring-1 ring-blue-300 text-blue-600 hover:bg-blue-50 disabled:opacity-50"
                >
                  {role}
                </button>
              ))}
            </div>
            <p className="text-xs text-gray-400 max-w-64">
              Demo logins: {DEMO_USERNAMES} (password: {DEMO_PASSWORD})
            </p>
          </div>
        ) : (
          <p className="text-xs text-gray-400 max-w-64">
            Demo logins: {DEMO_USERNAMES}
          </p>
        )}
      </form>
    </div>
  );
};

export default LoginPage;
