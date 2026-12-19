import React, { useId } from "react";
import { cn } from "@/components/ui/primitives";

/**
 * Canonical Cipher brand mark (Option 5: three horizontal rounded bars forming an abstract C).
 * Preserves the exact proportions (100 / 66 / 100 bar widths inside a 256x256 grid) with a metallic specular rim.
 */
export function CipherLogo({
  size = 28,
  framed = true,
  className,
}: {
  size?: number;
  framed?: boolean;
  className?: string;
}) {
  const gradId = useId().replace(/:/g, "");
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox={framed ? "28 28 200 200" : "68 68 120 120"}
      width={size}
      height={size}
      fill="none"
      aria-hidden="true"
      className={cn("shrink-0", className)}
    >
      {framed && (
        <>
          <defs>
            <linearGradient
              id={`rim-${gradId}`}
              x1="28"
              y1="28"
              x2="228"
              y2="228"
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0%" stopColor="#E9D5FF" stopOpacity="0.52" />
              <stop offset="48%" stopColor="#8B5CF6" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#60A5FA" stopOpacity="0.2" />
            </linearGradient>
          </defs>
          <rect
            x="29"
            y="29"
            width="198"
            height="198"
            rx="44"
            fill="#0B0A16"
            stroke={`url(#rim-${gradId})`}
            strokeWidth="3"
          />
        </>
      )}
      <rect x="78" y="76" width="100" height="22" rx="11" fill="#FAFAFA" />
      <rect x="78" y="117" width="66" height="22" rx="11" fill="#8B5CF6" />
      <rect x="78" y="158" width="100" height="22" rx="11" fill="#FAFAFA" />
    </svg>
  );
}
