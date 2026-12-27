import type { Metadata, Viewport } from "next";
import "@fontsource/karantina/hebrew-700.css";
import "@fontsource/karantina/latin-700.css";
import "@fontsource/ibm-plex-sans-hebrew/hebrew-400.css";
import "@fontsource/ibm-plex-sans-hebrew/hebrew-600.css";
import "@fontsource/ibm-plex-sans-hebrew/latin-400.css";
import "@fontsource/ibm-plex-sans-hebrew/latin-600.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "משחק המילים 2027",
  description: "לכל משתתף מילה אחת שאסור להגיד בכל 2027.",
};

export const viewport: Viewport = { themeColor: "#000000", colorScheme: "dark" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="he" dir="rtl">
      <body>{children}</body>
    </html>
  );
}
