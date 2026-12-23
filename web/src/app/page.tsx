import { DashboardShell } from "@/components/DashboardShell";
import { getDashboardData } from "@/lib/data";

export const revalidate = 60;

export default async function HomePage() {
  const { data } = await getDashboardData();
  return <DashboardShell initialData={data} />;
}
