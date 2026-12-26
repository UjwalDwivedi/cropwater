import type { ReactNode } from "react";
import { Info } from "lucide-react";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

/** Wraps any element with a tooltip. The child must be focusable for keyboard users. */
export function Tip({ label, children, side }: { label: ReactNode; children: ReactNode; side?: "top" | "bottom" | "left" | "right" }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent {...(side ? { side } : {})} className="max-w-64 text-pretty leading-snug">
        {label}
      </TooltipContent>
    </Tooltip>
  );
}

/** Small "i" button that explains the thing next to it. */
export function InfoTip({ label, name = "More information" }: { label: ReactNode; name?: string }) {
  return (
    <Tip label={label}>
      <button
        type="button"
        aria-label={name}
        className="inline-flex size-4 shrink-0 items-center justify-center rounded-full text-muted-foreground hover:text-foreground"
      >
        <Info className="size-3.5" />
      </button>
    </Tip>
  );
}
