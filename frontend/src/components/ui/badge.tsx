import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-medium tracking-wide uppercase",
  {
    variants: {
      variant: {
        default: "bg-muted text-foreground border border-border",
        brass: "bg-brass/15 text-primary border border-brass/35 dark:text-brass-soft",
        sage: "bg-sage/12 text-sage border border-sage/30 dark:text-emerald-300",
        terracotta: "bg-terracotta/12 text-terracotta border border-terracotta/30 dark:text-red-300",
        outline: "border border-current/30 text-current bg-transparent",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}
