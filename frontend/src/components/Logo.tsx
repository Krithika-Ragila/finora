export function Logo({ dark = false, compact = false }: { dark?: boolean; compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2">
      <svg viewBox="0 0 32 32" className="h-7 w-7" aria-hidden>
        <rect width="32" height="32" rx="6" fill={dark ? "#17263A" : "#101B2B"} />
        <path d="M9 23V9h14v3.5H13v2.5h8v3.5h-8V23z" fill="#39D6B0" />
      </svg>
      {!compact && (
        <span className={`font-display text-lg font-extrabold tracking-tight ${dark ? "text-white" : "text-navy-950"}`}>FINORA</span>
      )}
    </span>
  );
}
