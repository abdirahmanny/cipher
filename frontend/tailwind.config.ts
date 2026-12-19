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
        canvas: "#0E0A22",
        obsidian: "#0A0913",
        surface: {
          DEFAULT: "#100F1E",
          elevated: "#17152B",
          hover: "#1F1C38",
        },
        border: {
          DEFAULT: "#262140",
          strong: "#38305E",
        },
        accent: {
          DEFAULT: "#6D28D9",
          vibrant: "#7C3AED",
          soft: "#2E1065",
          muted: "#C4B5FD",
          sky: "#60A5FA",
        },
        text: {
          primary: "#F5F3FF",
          secondary: "#B8B2D8",
          muted: "#837CAE",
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
