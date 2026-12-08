import { api } from "@/lib/api";

const StudentAttendanceCard = async ({ id }: { id: string }) => {
  const percentage = await api.dashboard.studentAttendanceRate(id);

  return (
    <div className="">
      <h1 className="text-xl font-semibold">{percentage === null ? "-" : Math.round(percentage)}%</h1>
      <span className="text-sm text-gray-400">Attendance</span>
    </div>
  );
};

export default StudentAttendanceCard;
