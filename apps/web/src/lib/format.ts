const dateFormatter = new Intl.DateTimeFormat('fr-FR', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

/** Formate une date ISO en date française courte (« 5 juil. 2026 »). */
export function formatDate(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? '' : dateFormatter.format(date);
}

const relativeFormatter = new Intl.RelativeTimeFormat('fr-FR', { numeric: 'auto' });

/**
 * Date relative française (« il y a 3 min », « hier », « il y a 2 j »).
 * Au-delà d'une semaine, retombe sur la date courte de `formatDate`.
 */
export function relativeDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const diffMs = date.getTime() - Date.now();
  const diffSec = Math.round(diffMs / 1000);
  const absSec = Math.abs(diffSec);
  if (absSec < 60) return relativeFormatter.format(Math.round(diffSec / 1), 'second');
  const diffMin = Math.round(diffSec / 60);
  if (Math.abs(diffMin) < 60) return relativeFormatter.format(diffMin, 'minute');
  const diffHour = Math.round(diffMin / 60);
  if (Math.abs(diffHour) < 24) return relativeFormatter.format(diffHour, 'hour');
  const diffDay = Math.round(diffHour / 24);
  if (Math.abs(diffDay) < 7) return relativeFormatter.format(diffDay, 'day');
  return formatDate(iso);
}

/**
 * Formate un montant en dollars (fr-FR : virgule décimale). Sous 0,01 $ mais non nul →
 * « < 0,01 $ » ; zéro exact → « 0,00 $ ». Utilisé par le tableau de bord et le chat.
 */
export function formatUsd(usd: number): string {
  if (usd > 0 && usd < 0.01) return '< 0,01 $';
  return `${usd.toFixed(2).replace('.', ',')} $`;
}

/** Formate un timecode en secondes vers « mm:ss » (« h:mm:ss » au-delà d'une heure). */
export function formatTimecode(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = String(m).padStart(2, '0');
  const ss = String(s).padStart(2, '0');
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}
