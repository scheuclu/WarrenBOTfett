import { Analytics } from "@vercel/analytics/next";
import type { Metadata, Viewport } from "next";
import { Mona_Sans } from "next/font/google";
import { Footer } from "@/components/footer";
import { Header } from "@/components/header";
import { siteUrl } from "@/lib/site";
import "./globals.css";

const mona = Mona_Sans({ subsets: ["latin", "latin-ext"], axes: ["wdth"], variable: "--font-mona" });

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: { default: "WarrenBOTfett", template: "%s, WarrenBOTfett" },
  description: "An AI that researches, picks and trades stocks on its own, measured every day against the S&P 500.",
  openGraph: { siteName: "WarrenBOTfett", type: "website" },
  twitter: { card: "summary_large_image" },
  // Proves to Google Search Console that this site is ours. Removing it ends the access.
  verification: { google: "-ajhaf75wobxhGApIFugV6GfTaMbzj-YduPjfspFvzA" },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#eff3f3" },
    { media: "(prefers-color-scheme: dark)", color: "#08171c" },
  ],
};

const applyStoredTheme = `try{var t=localStorage.getItem("theme");if(t)document.documentElement.dataset.theme=t}catch{}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={mona.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: applyStoredTheme }} />
      </head>
      <body>
        <Header />
        {children}
        <Footer />
        {/* The script only exists on Vercel; elsewhere it would just 404. */}
        {process.env.VERCEL ? <Analytics /> : null}
      </body>
    </html>
  );
}
