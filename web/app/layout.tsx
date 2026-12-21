import type { Metadata, Viewport } from "next";
import { Red_Hat_Display, Red_Hat_Mono, Red_Hat_Text } from "next/font/google";
import CatchInstall from "@/components/CatchInstall";
import "./globals.css";

const display = Red_Hat_Display({ subsets: ["latin"], weight: "600", variable: "--ff-display" });
const body = Red_Hat_Text({ subsets: ["latin"], weight: ["400", "500"], variable: "--ff-body" });
const mono = Red_Hat_Mono({ subsets: ["latin"], weight: "400", variable: "--ff-mono" });

export const metadata: Metadata = {
  title: "Rebuilt",
  description: "Vehicle damage inspection",
  appleWebApp: { capable: true, title: "Rebuilt" }, // full screen from the iPhone home screen
  icons: { icon: "/icon-192.png", apple: "/icon-192.png" },
};
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover", themeColor: "#f5f1ea" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${body.variable} ${mono.variable}`}>
      <body>
        {children}
        <CatchInstall />
      </body>
    </html>
  );
}
