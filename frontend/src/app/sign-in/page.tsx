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

const LoginPage = () => {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginSchema>({ resolver: zodResolver(loginSchema) });

  const onSubmit = handleSubmit(async ({ username, password }) => {
    setError(null);
    const result = await api.auth.login(username, password);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    router.push(`/${result.user.role}`);
    router.refresh();
  });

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
        <p className="text-xs text-gray-400">
          Demo logins: admin1, teacher1, student1, parent1
          {process.env.NEXT_PUBLIC_DEMO_PASSWORD
            ? ` (password: ${process.env.NEXT_PUBLIC_DEMO_PASSWORD})`
            : ""}
        </p>
      </form>
    </div>
  );
};

export default LoginPage;
