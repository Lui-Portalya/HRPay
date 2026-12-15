import { Suspense } from "react";
import { AcceptInviteForm } from "@/components/auth-forms";

export default function Page() {
  return (
    <Suspense>
      <AcceptInviteForm />
    </Suspense>
  );
}
