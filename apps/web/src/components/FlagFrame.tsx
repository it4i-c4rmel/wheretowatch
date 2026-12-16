import type { ReactNode } from "react";

const SIZES = {
  sm: "h-3.5 w-[1.3125rem] rounded-[2px]",
  md: "h-4 w-6 rounded-[3px]",
  lg: "h-5 w-[1.875rem] rounded-[3px]",
};

/** Fixed-size 3:2 frame for a flag rendered by <Flag>. Safe in server and client code. */
export function FlagFrame({ flag, size = "md" }: { flag: ReactNode; size?: keyof typeof SIZES }) {
  return (
    <span className={`inline-block shrink-0 overflow-hidden ring-1 ring-white/15 ${SIZES[size]}`}>
      {flag}
    </span>
  );
}
