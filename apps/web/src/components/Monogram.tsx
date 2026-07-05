/** Monogramme Omniscia : anneau « O » et satellite, sur pastille accent. */
export function Monogram({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true" className="shrink-0">
      <rect width="28" height="28" rx="8" className="fill-accent" />
      <circle
        cx="14"
        cy="14.5"
        r="6"
        className="stroke-on-accent"
        strokeWidth="2"
        fill="none"
      />
      <circle cx="19.6" cy="8.4" r="2" className="fill-on-accent" />
    </svg>
  );
}
