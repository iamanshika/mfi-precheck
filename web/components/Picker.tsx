"use client";

import { useState } from "react";

import type { Sample } from "@/lib/data";
import { rupees } from "@/lib/run";

import styles from "./Picker.module.css";

const GROUPS: [string, string][] = [
  ["all", "All"],
  ["clean", "No problems"],
  ["incomplete", "Incomplete"],
  ["limits", "Over a limit"],
  ["mismatch", "Details don't match"],
];
const LANGUAGES: [string, string][] = [
  ["all", "Any language"],
  ["en", "English"],
  ["hi", "Hindi"],
];

function Chips({ label, options, value, onChange }: {
  label: string;
  options: [string, string][];
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <div className={styles.chips} role="group" aria-label={label}>
      {options.map(([id, text]) => (
        <button key={id} type="button" className={styles.chip} aria-pressed={value === id} onClick={() => onChange(id)}>
          {text}
        </button>
      ))}
    </div>
  );
}

/** The gallery of loan applications a visitor can hand to the agent. */
export function Picker({ samples, onPick }: { samples: Sample[]; onPick: (index: number) => void }) {
  const [group, setGroup] = useState("all");
  const [language, setLanguage] = useState("all");
  const matches = samples
    .map((sample, index) => ({ sample, index }))
    .filter(({ sample: s }) => (group === "all" || s.group === group) && (language === "all" || s.language === language));

  return (
    <div>
      <div className={styles.filters}>
        <Chips label="Kind of file" options={GROUPS} value={group} onChange={setGroup} />
        <Chips label="Language" options={LANGUAGES} value={language} onChange={setLanguage} />
      </div>
      <p className="small muted" aria-live="polite">
        {matches.length} {matches.length === 1 ? "application" : "applications"}
      </p>
      {matches.length === 0 && <p>No applications match both filters. Choose another language or kind of file.</p>}
      <ul className={styles.grid}>
        {matches.map(({ sample: s, index }) => (
          <li key={s.fileId}>
            <button type="button" className={styles.card} data-file={s.fileId} onClick={() => onPick(index)}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`/samples/${s.fileId}/${s.docs[0]}.thumb.webp`} alt="" loading="lazy" />
              <span className={styles.text}>
                <span className={styles.name}>{s.name}</span>
                <span className={styles.amount}>{rupees(s.proposed.amount)} loan</span>
                <span className={styles.scenario}>{s.label}</span>
                <span className={styles.meta}>
                  {s.fileId} · {s.language === "hi" ? "Hindi" : "English"} · {s.difficulty} scan
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
