import React, { useId } from "react";

/**
 * Crisp 1px vector wave ribbons + subtle geometric constellation lattice fading into the violet-indigo backdrop.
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
          y1="360"
          x2="1120"
          y2="540"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0%" stopColor="#C084FC" stopOpacity="0.52" />
          <stop offset="42%" stopColor="#818CF8" stopOpacity="0.3" />
          <stop offset="78%" stopColor="#38BDF8" stopOpacity="0.14" />
          <stop offset="100%" stopColor="#7C3AED" stopOpacity="0" />
        </linearGradient>
        <linearGradient
          id={`wb-${uid}`}
          x1="0"
          y1="420"
          x2="1280"
          y2="480"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0%" stopColor="#A855F7" stopOpacity="0.4" />
          <stop offset="45%" stopColor="#60A5FA" stopOpacity="0.24" />
          <stop offset="100%" stopColor="#38BDF8" stopOpacity="0" />
        </linearGradient>
        <radialGradient id={`mk-${uid}`} cx="22%" cy="46%" r="54%">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="1" />
          <stop offset="65%" stopColor="#FFFFFF" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
        </radialGradient>
        <mask id={`ms-${uid}`}>
          <rect width="1440" height="900" fill={`url(#mk-${uid})`} />
        </mask>
      </defs>

      <g mask={`url(#ms-${uid})`}>
        <path d="M -60 280 C 210 190, 420 510, 740 390 C 990 295, 1220 430, 1500 330" stroke={`url(#wv-${uid})`} strokeWidth="1.1" />
        <path d="M -60 296 C 220 212, 430 528, 740 408 C 995 312, 1225 446, 1500 348" stroke={`url(#wv-${uid})`} strokeWidth="1" />
        <path d="M -60 312 C 230 234, 440 546, 740 426 C 1000 330, 1230 462, 1500 366" stroke={`url(#wb-${uid})`} strokeWidth="0.95" />
        <path d="M -60 328 C 240 256, 450 564, 740 444 C 1005 348, 1235 478, 1500 384" stroke={`url(#wb-${uid})`} strokeWidth="0.9" />
        <path d="M -60 344 C 250 278, 460 582, 740 462 C 1010 366, 1240 494, 1500 402" stroke={`url(#wv-${uid})`} strokeWidth="0.85" />
        <path d="M -60 360 C 260 300, 470 600, 740 480 C 1015 384, 1245 510, 1500 420" stroke={`url(#wb-${uid})`} strokeWidth="0.8" />
        <path d="M -60 376 C 270 322, 480 618, 740 498 C 1020 402, 1250 526, 1500 438" stroke={`url(#wv-${uid})`} strokeWidth="0.75" />

        <g stroke="#DDD6FE" strokeOpacity="0.3" strokeWidth="0.85">
          <line x1="62" y1="262" x2="148" y2="218" />
          <line x1="148" y1="218" x2="246" y2="274" />
          <line x1="246" y1="274" x2="162" y2="342" />
          <line x1="162" y1="342" x2="62" y2="262" />
          <line x1="148" y1="218" x2="162" y2="342" />
          <line x1="246" y1="274" x2="348" y2="322" />
          <line x1="162" y1="342" x2="286" y2="404" />
          <line x1="348" y1="322" x2="286" y2="404" />
          <line x1="148" y1="218" x2="292" y2="205" />
          <line x1="292" y1="205" x2="246" y2="274" />
          <line x1="292" y1="205" x2="394" y2="260" />
          <line x1="394" y1="260" x2="348" y2="322" />
        </g>
        <g>
          <circle cx="62" cy="262" r="2.2" fill="#E9D5FF" fillOpacity="0.8" />
          <circle cx="148" cy="218" r="2.6" fill="#FFFFFF" fillOpacity="0.9" />
          <circle cx="246" cy="274" r="2.4" fill="#C4B5FD" fillOpacity="0.85" />
          <circle cx="162" cy="342" r="2.2" fill="#A5F3FC" fillOpacity="0.75" />
          <circle cx="292" cy="205" r="2" fill="#DDD6FE" fillOpacity="0.7" />
          <circle cx="348" cy="322" r="2.1" fill="#93C5FD" fillOpacity="0.7" />
          <circle cx="286" cy="404" r="1.8" fill="#C4B5FD" fillOpacity="0.6" />
          <circle cx="394" cy="260" r="1.7" fill="#A78BFA" fillOpacity="0.55" />
        </g>
      </g>
    </svg>
  );
}
