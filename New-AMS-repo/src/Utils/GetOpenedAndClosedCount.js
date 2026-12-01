import { getConsultantTickets } from "./GetConsultantTickets";

const DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

const toLocalDayKey = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
    d.getDate()
  ).padStart(2, "0")}`;

/**
 * Compute opened vs closed ticket counts for module-wise consultant tickets.
 * - Closed: `ticketStatus` === "Closed" (case-insensitive, trimmed)
 * - Opened: all other tickets
 * Also builds a 7-day breakdown (by `createddate`) for the 7-day chart bars.
 */
export async function getOpenedAndClosedCount(ticketsInput) {
  let tickets = Array.isArray(ticketsInput) ? ticketsInput : null;
  if (!tickets) {
    const res = await getConsultantTickets();
    tickets = Array.isArray(res?.tickets) ? res.tickets : [];
  }

  let openedCount = 0;
  let closedCount = 0;

  // Build rolling last 7 days buckets ending today
  const today = new Date();
  const dailyMap = new Map();
  const dailySeries = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() - i);
    const key = toLocalDayKey(d);
    const entry = {
      key,
      label: DAY_NAMES[d.getDay()],
      opened: 0,
      closed: 0,
    };
    dailyMap.set(key, entry);
    dailySeries.push(entry);
  }

  for (const ticket of tickets) {
    const status = String(ticket?.ticketStatus || "").trim().toLowerCase();
    const isClosed = status === "closed";

    if (isClosed) {
      closedCount++;
    } else {
      openedCount++;
    }

    const rawDate = ticket?.createddate || ticket?.createdDate;
    if (rawDate) {
      const parsed = new Date(rawDate);
      if (!isNaN(parsed.getTime())) {
        const dayKey = toLocalDayKey(parsed);
        const bucket = dailyMap.get(dayKey);
        if (bucket) {
          if (isClosed) {
            bucket.closed++;
          } else {
            bucket.opened++;
          }
        }
      }
    }
  }

  const maxBar = Math.max(
    1,
    ...dailySeries.map((d) => Math.max(d.opened, d.closed))
  );

  const chartDays = dailySeries.map((d) => ({
    ...d,
    openedPct: d.opened > 0 ? Math.max(15, Math.round((d.opened / maxBar) * 100)) : 0,
    closedPct: d.closed > 0 ? Math.max(15, Math.round((d.closed / maxBar) * 100)) : 0,
  }));

  return {
    openedCount,
    closedCount,
    total: tickets.length,
    chartDays,
  };
}

export default getOpenedAndClosedCount;
