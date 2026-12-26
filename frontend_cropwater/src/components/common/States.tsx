import type { ReactNode } from "react";
import { AlertTriangle, Inbox, RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function ErrorState({
  title = "This data could not be loaded",
  error,
  onRetry,
  className,
}: {
  title?: string;
  error?: unknown;
  onRetry?: () => void;
  className?: string;
}) {
  const detail = error instanceof Error ? error.message : undefined;
  return (
    <div role="alert" className={cn("flex flex-col items-center gap-3 px-6 py-10 text-center", className)}>
      <span className="flex size-10 items-center justify-center rounded-full bg-warning-soft text-warning-foreground">
        <AlertTriangle className="size-5" />
      </span>
      <div>
        <p className="text-sm font-semibold">{title}</p>
        {detail ? <p className="mt-1 max-w-sm text-xs text-muted-foreground">{detail}</p> : null}
      </div>
      {onRetry ? (
        <Button size="sm" variant="outline" onClick={onRetry}>
          <RotateCw className="size-3.5" /> Try again
        </Button>
      ) : null}
    </div>
  );
}

export function EmptyState({ title, children, className }: { title: string; children?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center gap-2 px-6 py-10 text-center", className)}>
      <span className="flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
        <Inbox className="size-5" />
      </span>
      <p className="text-sm font-semibold">{title}</p>
      {children ? <div className="max-w-sm text-xs text-muted-foreground">{children}</div> : null}
    </div>
  );
}

export function Swatch({ color, className, dashed }: { color: string; className?: string; dashed?: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={cn("inline-block size-3 shrink-0 rounded-[3px] border border-foreground/15", dashed && "border-dashed border-foreground/60", className)}
      style={{ backgroundColor: color }}
    />
  );
}

/** Status / class pill with a colour dot; text stays in the foreground colour for contrast. */
export function ClassPill({ color, children, className }: { color: string; children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border bg-card px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
        className,
      )}
    >
      <span aria-hidden="true" className="size-2.5 rounded-full border border-foreground/20" style={{ backgroundColor: color }} />
      {children}
    </span>
  );
}

export function SectionCard({ title, action, children, className }: { title: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("surface-card p-4", className)}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="flex min-w-0 items-center gap-1.5 text-sm font-semibold">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}
