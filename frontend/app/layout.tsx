import type { ReactNode } from "react";
import { ThemeProvider } from "../components/theme-provider";

export const metadata = {
  title: "Tech Impact Monitor",
  description: "Impact-driven tech news dashboard",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="th" suppressHydrationWarning>
      <body className="bg-white text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
        <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
          {children}
        </ThemeProvider>
      </body>
    </html>
  );
}
