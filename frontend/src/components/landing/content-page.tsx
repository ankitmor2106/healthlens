import { cn } from "@/lib/utils";

/** Readable layout for static content pages. */
export function ContentPage({ title, intro, children, className, meta }: { title: string; intro?: string; meta?: string; children: React.ReactNode; className?: string }) {
  return (
    <article className={cn("mx-auto w-full max-w-3xl px-4 py-12 sm:px-6 sm:py-16", className)}>
      <header className="mb-10 space-y-3 border-b border-border pb-8">
        <h1 className="text-balance text-3xl font-semibold tracking-tight sm:text-4xl">{title}</h1>
        {meta ? <p className="text-sm text-muted-foreground">{meta}</p> : null}
        {intro ? <p className="text-lg leading-relaxed text-muted-foreground">{intro}</p> : null}
      </header>
      <div className="space-y-10">{children}</div>
    </article>
  );
}

export function ContentSection({ title, children, id }: { title: string; children: React.ReactNode; id?: string }) {
  return (
    <section aria-labelledby={id} className="space-y-3">
      <h2 id={id} className="text-xl font-semibold tracking-tight">
        {title}
      </h2>
      <div className="space-y-3 text-[15px] leading-relaxed text-foreground/85">{children}</div>
    </section>
  );
}
