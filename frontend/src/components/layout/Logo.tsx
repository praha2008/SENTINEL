export function Logo({ compact }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 64 64" className="h-8 w-8" aria-hidden>
        <defs>
          <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="rgb(var(--accent))" /><stop offset="1" stopColor="rgb(var(--crimson))" /></linearGradient>
        </defs>
        <path d="M32 7 53 15.5V32c0 12.5-8.8 21.3-21 25-12.2-3.7-21-12.5-21-25V15.5z" fill="rgb(var(--accent) / 0.06)" stroke="url(#lg)" strokeWidth="3.2" strokeLinejoin="round" />
        <circle cx="32" cy="31" r="8" fill="none" stroke="rgb(var(--accent))" strokeWidth="2.6" />
        <circle cx="32" cy="31" r="2.6" fill="rgb(var(--crimson))" />
      </svg>
      {!compact && (
        <div className="leading-none">
          <div className="font-display text-[15px] font-bold tracking-[0.28em] text-ink">SENTINEL</div>
          <div className="mt-1 text-[9px] uppercase tracking-[0.2em] text-faint">Finance command</div>
        </div>
      )}
    </div>
  )
}
