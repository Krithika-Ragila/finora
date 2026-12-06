/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#101B2B", 900: "#17263A", 800: "#22344D", 700: "#2E4462", 600: "#4A6080" },
        mint: { 50: "#E9FBF6", 100: "#C9F4E8", 400: "#5FDFC0", 500: "#39D6B0", 600: "#1FB894", 700: "#138A6F" },
        ink: { DEFAULT: "#101B2B", muted: "#5B6878", faint: "#8A96A5" },
        line: "#E2E7EE",
        canvas: "#F4F6F9",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["Manrope", "Inter", "system-ui", "sans-serif"],
      },
      borderRadius: { DEFAULT: "6px", md: "6px", lg: "8px" },
    },
  },
  plugins: [],
};
