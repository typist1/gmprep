const TABS = [
  { page: 'insights', name: 'Where you slip' },
  { page: 'progress', name: 'Progress' },
] as const

/** The two pages under Insights. */
export function InsightsTabs({ page }: { page: (typeof TABS)[number]['page'] }) {
  return (
    <nav className="insights-tabs" aria-label="Insights">
      {TABS.map((tab) => (
        <a key={tab.page} href={`#/${tab.page}`} aria-current={tab.page === page ? 'page' : undefined}>
          {tab.name}
        </a>
      ))}
    </nav>
  )
}
