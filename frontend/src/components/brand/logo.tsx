import { cn } from "@/lib/utils";

/** HealthLens mark: a lens with a calm pulse line. Decorative; pair with visible text. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8", className)} aria-hidden focusable="false">
      <rect width="32" height="32" rx="9" className="fill-primary" />
      <circle cx="14.5" cy="14.5" r="7.5" fill="none" stroke="white" strokeWidth="2.2" />
      <path d="M8.5 14.8h2.6l1.5-3 2.4 6 1.6-3h2.6" fill="none" stroke="white" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M20.2 20.2l4.6 4.6" stroke="white" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ className, showText = true, textClassName }: { className?: string; showText?: boolean; textClassName?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark />
      {showText ? (
        <span className={cn("text-[17px] font-semibold tracking-tight text-foreground", textClassName)}>
          HealthLens <span className="text-primary">AI</span>
        </span>
      ) : null}
    </span>
  );
}
