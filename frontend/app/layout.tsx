import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Prism", description: "Read any chapter through what you already know." };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans">{children}</body>
    </html>
  );
}
