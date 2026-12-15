import { LocaleSwitcher } from "@/components/locale-switcher";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-4">
      <div className="w-full max-w-md space-y-4">
        <div className="flex items-center justify-between">
          <span className="text-xl font-bold text-indigo-700">HRPay</span>
          <LocaleSwitcher />
        </div>
        {children}
      </div>
    </main>
  );
}
