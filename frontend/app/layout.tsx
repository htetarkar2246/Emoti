import "./globals.css";
import type { Metadata } from "next";
import { JetBrains_Mono } from "next/font/google";
import ThemeProvider from "@/components/theme/ThemeProvider";

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "700"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Emoti Dashboard",
  description: "AIoT emotion robot booth dashboard"
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html:
              "(function(){try{var k='emoti_guest_theme';var legacy='emoti_theme';var t=localStorage.getItem(k)||localStorage.getItem(legacy)||'mission';if(!/^(mission|space|amber|forest|mono)$/.test(t)){t='mission';}localStorage.setItem(k,t);document.documentElement.setAttribute('data-theme',t);}catch(e){document.documentElement.setAttribute('data-theme','mission');}})();",
          }}
        />
      </head>
      <body className={jetbrainsMono.variable}>
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
