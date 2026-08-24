/*
 * format.js — one place that decides how a number looks.
 *
 * The design mixes two conventions inside a single HUD: "3.412 km" (dot as a
 * thousands separator) sitting next to "38.4 km/h" (dot as a decimal point).
 * No spec states a rule, so one is stated here and every screen uses it —
 * because the alternative is nine screens each reaching for `toFixed` and the
 * app disagreeing with itself about what a dot means.
 *
 * The rule, Vietnamese convention:
 *   thousands  →  dot        3.412 km · 1.284 ô
 *   decimals   →  comma      38,4 km/h · 4,0 m · 0,26 s
 *   coordinates→  dot        16.06342, 108.22083
 *
 * Coordinates keep the international convention on purpose: they are technical
 * data people copy into other tools, and a comma there would be pasted into a
 * field expecting a dot — or worse, silently read as a separator between two
 * numbers.
 */

/** Vietnamese digit grouping, applied to the integer part only. */
function group(intPart) {
  return intPart.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

/**
 * A plain number. `decimals` digits after the comma, thousands grouped.
 *
 *   num(3412)        -> "3.412"
 *   num(38.42, 1)    -> "38,4"
 *   num(0.2637, 2)   -> "0,26"
 */
export function num(value, decimals = 0) {
  if (value == null || !Number.isFinite(Number(value))) return '—';
  const fixed = Math.abs(Number(value)).toFixed(decimals);
  const [whole, frac] = fixed.split('.');
  const sign = Number(value) < 0 ? '−' : '';      // U+2212, not a hyphen
  return sign + group(whole) + (frac ? `,${frac}` : '');
}

/** Distance, choosing the unit the way a human would read it. */
export function distance(metres) {
  if (metres == null || !Number.isFinite(Number(metres))) return '—';
  const m = Number(metres);
  if (m < 1000) return `${num(m, 0)} m`;
  // Below 100 km one decimal is informative; above it, it is noise.
  return m < 100_000 ? `${num(m / 1000, 1)} km` : `${num(m / 1000, 0)} km`;
}

/** Speed, from metres per second — the unit the engine works in. */
export function speed(metresPerSecond) {
  if (metresPerSecond == null || !Number.isFinite(Number(metresPerSecond))) {
    return '—';
  }
  return `${num(Number(metresPerSecond) * 3.6, 1)} km/h`;
}

export function altitude(metres) {
  if (metres == null || !Number.isFinite(Number(metres))) return '—';
  return `${num(Math.round(Number(metres)), 0)} m`;
}

export function bearing(degrees) {
  if (degrees == null || !Number.isFinite(Number(degrees))) return '—';
  return `${Math.round(Number(degrees)) % 360}°`;
}

/**
 * A coordinate pair. Five decimals is ~1 m — the precision the design shows,
 * and enough that two adjacent fixes are distinguishable.
 */
export function coord(lat, lon) {
  if (!Number.isFinite(Number(lat)) || !Number.isFinite(Number(lon))) return '—';
  return `${Number(lat).toFixed(5)}, ${Number(lon).toFixed(5)}`;
}

/** Elapsed or remaining time as a clock. `04:12:37`, or `12:37` under an hour. */
export function clock(seconds) {
  if (seconds == null || !Number.isFinite(Number(seconds))) return '—';
  const total = Math.max(0, Math.round(Number(seconds)));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return h ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

/**
 * A long duration in words — for an ETA measured in days, where a clock
 * reading `2045:18:00` tells nobody anything.
 *
 *   duration(307200) -> "~85 g 20′"
 */
export function duration(seconds) {
  if (seconds == null || !Number.isFinite(Number(seconds))) return '—';
  const total = Math.max(0, Math.round(Number(seconds)));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  if (h >= 1) return `~${num(h)} g ${String(m).padStart(2, '0')}′`;
  return `~${m}′`;
}

/** File sizes, for the cache statistics the settings screen shows. */
export function megabytes(mb) {
  if (mb == null || !Number.isFinite(Number(mb))) return '—';
  const v = Number(mb);
  return v >= 1024 ? `${num(v / 1024, 1)} GB` : `${num(v, 1)} MB`;
}

/** A count with its noun, e.g. `320 điểm`. */
export function count(n, noun) {
  return `${num(n)} ${noun}`;
}

/** Seconds with one decimal, for latency: `0,26 s` · `2,1 s`. */
export function seconds(value) {
  if (value == null || !Number.isFinite(Number(value))) return '—';
  const v = Number(value);
  return v < 1 ? `${num(v, 2)} s` : `${num(v, 1)} s`;
}

/** Milliseconds, for the network probes in diagnostics: `214 ms`. */
export function millis(value) {
  if (value == null || !Number.isFinite(Number(value))) return '—';
  return `${num(Math.round(Number(value)))} ms`;
}
