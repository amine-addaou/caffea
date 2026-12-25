import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap font-medium transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brass focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
  {
    variants: {
      variant: {
        primary:
          "rounded-full bg-primary text-primary-foreground shadow-sm hover:opacity-92 active:scale-[0.98]",
        editorial:
          "rounded-full border border-current bg-transparent px-6 hover:bg-current/10 active:scale-[0.98]",
        editorialSolid:
          "rounded-full bg-obsidian text-cream hover:bg-obsidian/90 dark:bg-cream dark:text-obsidian dark:hover:bg-cream/90 shadow-sm",
        gold:
          "rounded-full bg-brass text-obsidian font-semibold shadow-md hover:bg-brass-soft active:scale-[0.98]",
        secondary:
          "rounded-xl bg-muted text-foreground border border-border hover:bg-muted/80",
        ghost:
          "rounded-xl text-foreground hover:bg-muted/70",
        destructive:
          "rounded-xl bg-terracotta text-white hover:opacity-92",
      },
      size: {
        sm: "h-9 px-4 text-xs tracking-wide",
        md: "h-11 px-5 text-sm",
        lg: "h-12 px-7 text-sm tracking-wide",
        icon: "h-10 w-10 rounded-full",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  )
);
Button.displayName = "Button";

export { buttonVariants };
