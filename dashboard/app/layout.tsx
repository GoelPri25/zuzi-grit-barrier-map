import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { LiveRefresh } from "@/components/live/LiveRefresh";
import "./globals.css";

// next/font downloads Inter at build time and serves it from our own origin,
// so viewers make no request to Google.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });

export const metadata: Metadata = {
  title: "GRIT accountability map",
  description: "Where survivors were turned away or re-traumatized. Synthetic demo data.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable}>
      <body>
        {children}
        <LiveRefresh />
      </body>
    </html>
  );
}
