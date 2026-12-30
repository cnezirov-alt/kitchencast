import type { Metadata } from "next";
import { Backdrop } from "@/components/Backdrop";
import { I18nProvider } from "@/lib/i18n";
import "./globals.css";

export const metadata: Metadata = {
  title: "KitchenCast — Restaurant Demand & Inventory Planning",
  description: "Forecast portions, translate recipes into ingredients, order what is missing and cut kitchen waste.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Backdrop />
        <I18nProvider>{children}</I18nProvider>
      </body>
    </html>
  );
}
