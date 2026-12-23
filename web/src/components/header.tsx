import Image from "next/image";
import Link from "next/link";
import { Suspense } from "react";
import mascot from "@/assets/mascot.png";
import s from "./header.module.css";
import { Nav, NavLinks } from "./nav";
import { ThemeToggle } from "./theme-toggle";

export function Header() {
  return (
    // Named inline because CSS Modules would rename it, and globals.css refers to it.
    <header className={`wrap ${s.header}`} style={{ viewTransitionName: "site-header" }}>
      <Link href="/" className={s.brand}>
        <Image src={mascot} alt="" width={40} height={40} className={s.face} priority />
        WarrenBOTfett
      </Link>
      <Suspense fallback={<NavLinks pathname={null} />}>
        <Nav />
      </Suspense>
      <ThemeToggle />
    </header>
  );
}
