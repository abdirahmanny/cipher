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
        canvas: "#07070A",
        obsidian: "#0A0A0F",
        surface: {
          DEFAULT: "#101016",
          elevated: "#16161F",
          hover: "#1D1D29",
        },
        border: {
          DEFAULT: "#22222E",
          strong: "#323244",
        },
        accent: {
          DEFAULT: "#7C3AED",
          vibrant: "#8B5CF6",
          soft: "#241447",
          muted: "#A78BFA",
          sky: "#94A3B8",
        },
        text: {
          primary: "#F4F4F8",
          secondary: "#A1A1AA",
          muted: "#71717A",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "Inter", "ui-sans-serif", "system-ui", "-apple-system", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
