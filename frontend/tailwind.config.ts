import type { Config } from "tailwindcss";

// Prism colours: the knowledge colours plus the deck theme
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#D9D7CB", ink: "#2F4A3C", olive: "#A3B18A", card: "#F4F3EC",
        known: "#A9C99A",     // green
        bridge: "#EFD879",    // yellow
        fresh: "#D98A7E",     // red
        blind: "#B39DDB",     // purple
        outside: "#BDBDB5",   // grey
      },
      fontFamily: { sans: ["Raleway", "ui-sans-serif", "system-ui"], display: ["'Bodoni Moda'", "Georgia", "serif"] },
    },
  },
  plugins: [],
};
export default config;
