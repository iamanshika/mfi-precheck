"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import styles from "./Tabs.module.css";

export interface TabItem {
  id: string;
  label: string;
}

/** An accessible row of tabs: arrow keys, Home and End move between them. Panels need id `panel-<id>`. */
export function TabList({
  tabs,
  active,
  onSelect,
  label,
  className,
}: {
  tabs: TabItem[];
  active: string;
  onSelect: (id: string) => void;
  label: string;
  className?: string;
}) {
  const list = useRef<HTMLDivElement>(null);
  const onKey = (e: KeyboardEvent) => {
    const i = tabs.findIndex((t) => t.id === active);
    const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const next = tabs[(to + tabs.length) % tabs.length];
    onSelect(next.id);
    list.current?.querySelector<HTMLElement>(`#tab-${next.id}`)?.focus();
  };
  // on a phone the row scrolls sideways; keep the current tab in view
  useEffect(() => {
    const row = list.current;
    const tab = row?.querySelector<HTMLElement>(`#tab-${active}`);
    if (row && tab) row.scrollTo({ left: tab.offsetLeft - (row.clientWidth - tab.clientWidth) / 2 });
  }, [active]);
  return (
    <div ref={list} role="tablist" aria-label={label} className={`${styles.list} ${className ?? ""}`} onKeyDown={onKey}>
      {tabs.map((t) => (
        <button
          key={t.id}
          id={`tab-${t.id}`}
          role="tab"
          type="button"
          aria-selected={t.id === active}
          aria-controls={`panel-${t.id}`}
          tabIndex={t.id === active ? 0 : -1}
          className={styles.tab}
          onClick={() => onSelect(t.id)}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

/** The page: a sticky bar of tabs over one visible panel. The tab is in the URL hash, so links and Back work. */
export function PageTabs({ title, tabs }: { title: string; tabs: (TabItem & { content: ReactNode })[] }) {
  const [active, setActive] = useState(tabs[0].id);

  useEffect(() => {
    const fromHash = () => {
      const id = window.location.hash.slice(1);
      setActive(tabs.some((t) => t.id === id) ? id : tabs[0].id);
      window.scrollTo({ top: 0, behavior: "instant" });
    };
    if (window.location.hash) fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
    // the tab ids never change after the page is built
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <>
      <div className={styles.bar}>
        <div className={`wrap ${styles.barInner}`}>
          <a href={`#${tabs[0].id}`} className={styles.brand}>
            {title}
          </a>
          <TabList
            tabs={tabs}
            active={active}
            label="Sections"
            onSelect={(id) => {
              window.location.hash = id;
            }}
          />
        </div>
      </div>
      <main>
        {tabs.map((t) => (
          <div key={t.id} id={`panel-${t.id}`} role="tabpanel" aria-labelledby={`tab-${t.id}`} hidden={t.id !== active}>
            {t.content}
          </div>
        ))}
      </main>
    </>
  );
}
