const DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;

/**
 * Returns the UTC calendar date of the supplied clock reading, at midnight.
 */
export function utcToday(clock: () => Date): Date {
  const now = clock();
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
}

/**
 * Parses a strict YYYY-MM-DD string into a UTC date at midnight, returning
 * null when the value is not a real calendar date (for example 2026-02-30).
 */
export function parseUtcCalendarDate(value: string): Date | null {
  const match = DATE_PATTERN.exec(value);
  if (!match) {
    return null;
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(Date.UTC(year, month - 1, day));

  if (
    date.getUTCFullYear() !== year ||
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day
  ) {
    return null;
  }

  return date;
}

/**
 * True when the deadline is a real calendar date strictly after today's UTC
 * date, where "today" comes from the injected clock.
 */
export function isDeadlineStrictlyAfterTodayUtc(value: string, clock: () => Date): boolean {
  const deadline = parseUtcCalendarDate(value);
  if (deadline === null) {
    return false;
  }
  return deadline.getTime() > utcToday(clock).getTime();
}
