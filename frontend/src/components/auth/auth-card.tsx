import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export function AuthCard({ title, subtitle, children, footer, className, icon }: { title: string; subtitle?: string; children: React.ReactNode; footer?: React.ReactNode; className?: string; icon?: React.ReactNode }) {
  return (
    <Card className={cn("p-6 sm:p-8", className)}>
      {icon ? <div className="mb-4">{icon}</div> : null}
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {subtitle ? <p className="mt-1.5 text-sm text-muted-foreground">{subtitle}</p> : null}
      <div className="mt-6">{children}</div>
      {footer ? <div className="mt-6 border-t border-border pt-5 text-center text-sm text-muted-foreground">{footer}</div> : null}
    </Card>
  );
}
