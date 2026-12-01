import Link from "next/link";
import type { ReactNode } from "react";

type Section = "home" | "explore" | "playground" | "history";
const links = [
  { href: "/", name: "Home", id: "home" },
  { href: "/explore", name: "Explore data", id: "explore" },
  { href: "/playground", name: "Playground", id: "playground" },
  { href: "/playground?view=history", name: "Run history", id: "history" },
] as const;

export function Shell({ active, children }: { active: Section; children: ReactNode }) {
  return <div className="app-shell">
    <a className="skip-link" href="#main-content">Skip to content</a>
    <aside className="sidebar">
      <Link href="/" className="brand">
        <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span><span>Haki Africa</span>
      </Link>
      <nav className="sidebar-nav" aria-label="Main navigation">
        {links.map(link => <Link key={link.id} href={link.href} aria-current={active === link.id ? "page" : undefined}>{link.name}</Link>)}
      </nav>
    </aside>
    <main id="main-content" className="shell-main" tabIndex={-1}>{children}</main>
  </div>;
}
