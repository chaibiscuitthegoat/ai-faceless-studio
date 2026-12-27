import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Faceless Studio",
  description: "One Studio. Endless Possibilities.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
