"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import s from "./header.module.css";

const LINKS = [
  { href: "/", label: "Performance", owns: [] },
  { href: "/theses", label: "Theses", owns: ["/theses/"] },
  { href: "/activity", label: "Activity", owns: ["/runs/"] },
  { href: "/plan", label: "Plan", owns: [] },
] as const;

export function NavLinks({ pathname }: { pathname: string | null }) {
  return (
    <nav className={s.nav} aria-label="Main">
      {LINKS.map(({ href, label, owns }) => {
        const here = pathname === href;
        const inside = owns.some((prefix) => pathname?.startsWith(prefix));
        return (
          <Link key={href} href={href} className={s.link} aria-current={here ? "page" : inside ? "true" : undefined}>
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

export function Nav() {
  return <NavLinks pathname={usePathname()} />;
}
