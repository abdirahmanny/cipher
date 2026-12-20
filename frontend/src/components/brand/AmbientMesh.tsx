import React, { useId } from "react";

/**
 * 1px pewter-slate silk wave ribbons and minimal constellation geometry.
 */
export function AmbientMesh({ className }: { className?: string }) {
  const uid = useId().replace(/:/g, "");
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 1440 900"
      preserveAspectRatio="xMidYMid slice"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <defs>
        <linearGradient
          id={`wv-${uid}`}
          x1="0"
          y1="380"
          x2="1320"
          y2="460"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0%" stopColor="#94A3B8" stopOpacity="0.22" />
          <stop offset="48%" stopColor="#A1A1AA" stopOpacity="0.16" />
          <stop offset="76%" stopColor="#A78BFA" stopOpacity="0.2" />
          <stop offset="100%" stopColor="#7C3AED" stopOpacity="0" />
        </linearGradient>
        <linearGradient
          id={`wb-${uid}`}
          x1="0"
          y1="420"
          x2="1360"
          y2="500"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0%" stopColor="#71717A" stopOpacity="0.18" />
          <stop offset="55%" stopColor="#94A3B8" stopOpacity="0.14" />
          <stop offset="100%" stopColor="#8B5CF6" stopOpacity="0" />
        </linearGradient>
        <radialGradient id={`mk-${uid}`} cx="50%" cy="48%" r="60%">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="1" />
          <stop offset="70%" stopColor="#FFFFFF" stopOpacity="0.5" />
          <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
        </radialGradient>
        <mask id={`ms-${uid}`}>
          <rect width="1440" height="900" fill={`url(#mk-${uid})`} />
        </mask>
      </defs>

      <g mask={`url(#ms-${uid})`}>
        <path d="M -60 400 C 210 340, 480 540, 820 420 C 1070 330, 1270 375, 1500 325" stroke={`url(#wv-${uid})`} strokeWidth="1" />
        <path d="M -60 418 C 220 358, 490 558, 830 438 C 1080 348, 1280 393, 1500 343" stroke={`url(#wb-${uid})`} strokeWidth="0.95" />
        <path d="M -60 436 C 230 376, 500 576, 840 456 C 1090 366, 1290 411, 1500 361" stroke={`url(#wv-${uid})`} strokeWidth="0.9" />
        <path d="M -60 454 C 240 394, 510 594, 850 474 C 1100 384, 1300 429, 1500 379" stroke={`url(#wb-${uid})`} strokeWidth="0.85" />
        <path d="M -60 472 C 250 412, 520 612, 860 492 C 1110 402, 1310 447, 1500 397" stroke={`url(#wv-${uid})`} strokeWidth="0.75" />

        {/* Subtle constellation geometry framing the right visual focal area */}
        <g stroke="#A1A1AA" strokeOpacity="0.22" strokeWidth="0.85">
          <line x1="870" y1="548" x2="962" y2="612" />
          <line x1="962" y1="612" x2="1068" y2="564" />
          <line x1="962" y1="612" x2="904" y2="660" />
          <line x1="1136" y1="212" x2="1238" y2="246" />
          <line x1="1238" y1="246" x2="1264" y2="352" />
          <line x1="1192" y1="322" x2="1238" y2="246" />
        </g>
        <g>
          <circle cx="870" cy="548" r="2" fill="#D4D4D8" fillOpacity="0.55" />
          <circle cx="962" cy="612" r="2.2" fill="#E4E4E7" fillOpacity="0.6" />
          <circle cx="1068" cy="564" r="1.9" fill="#A78BFA" fillOpacity="0.55" />
          <circle cx="904" cy="660" r="1.8" fill="#A1A1AA" fillOpacity="0.45" />
          <circle cx="1136" cy="212" r="2" fill="#D4D4D8" fillOpacity="0.5" />
          <circle cx="1238" cy="246" r="2.2" fill="#E4E4E7" fillOpacity="0.6" />
          <circle cx="1264" cy="352" r="1.8" fill="#A78BFA" fillOpacity="0.5" />
        </g>
      </g>
    </svg>
  );
}
