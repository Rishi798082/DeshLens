import Link from "next/link";

export type HeaderView = "global" | "domain" | "subnational";

const TABS: { key: HeaderView; label: string; href: string }[] = [
  { key: "global", label: "Global", href: "/global" },
  { key: "domain", label: "Domain", href: "/global?domain=Healthcare" },
  { key: "subnational", label: "Sub-National", href: "/" },
];

export default function SiteHeader({
  active,
  topic = "Countries · States · Indicators",
}: {
  active: HeaderView;
  topic?: string;
}) {
  return (
    <header className="site-header">
      <Link href="/" className="brand" aria-label="DeshLens home">
        <span className="brand-mark" aria-hidden="true">
          D
        </span>
        <span>
          <strong>DeshLens</strong>
          <small>Governance Intelligence</small>
        </span>
      </Link>
      <nav className="view-tabs" aria-label="DeshLens views">
        {TABS.map((tab) => (
          <Link
            key={tab.key}
            href={tab.href}
            className={
              tab.key === active ? "view-tab is-active" : "view-tab"
            }
            aria-current={tab.key === active ? "page" : undefined}
          >
            {tab.label}
          </Link>
        ))}
      </nav>
      <span className="header-topic">{topic}</span>
    </header>
  );
}
