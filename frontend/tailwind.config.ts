import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#0B0F14",
        surface: {
          DEFAULT: "#11161D",
          elevated: "#171E28",
          hover: "#1D2633",
        },
        border: {
          DEFAULT: "#222B3A",
          strong: "#2E3A4E",
        },
        accent: {
          DEFAULT: "#3B82F6",
          soft: "#1E3A5F",
          muted: "#60A5FA",
        },
        text: {
          primary: "#E6EDF7",
          secondary: "#94A3B8",
          muted: "#64748B",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "Inter", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
