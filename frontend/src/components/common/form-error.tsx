import { AlertCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export function FieldMessage({ id, children, className }: { id: string; children?: React.ReactNode; className?: string }) {
  if (!children) return null;
  return (
    <p id={id} className={cn("flex items-start gap-1.5 text-sm font-medium text-emergency-strong", className)}>
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  );
}
