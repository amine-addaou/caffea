import { setRequestLocale } from "next-intl/server";
import { EmployeeManagementView } from "@/components/employees/employee-management-view";

export default async function EmployeesPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <EmployeeManagementView />;
}
