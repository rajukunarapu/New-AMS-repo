import { getConsultantTickets } from "./GetConsultantTickets";

/**
 * Compute ageing bucket counts for module-wise consultant tickets by comparing
 * today's date/time against each ticket's `createddate` property.
 *
 * Buckets:
 * - under24Hours: age < 24 hours
 * - oneToThreeDays: 1 to 3 days
 * - tenToFifteenDays: 10 to 15 days
 * - overFifteenDays: > 15 days
 */
export async function getConsultantAgeingCount(ticketsInput) {
  let tickets = Array.isArray(ticketsInput) ? ticketsInput : null;
  if (!tickets) {
    const res = await getConsultantTickets();
    tickets = Array.isArray(res?.tickets) ? res.tickets : [];
  }

  const now = new Date();
  let under24Hours = 0;
  let oneToThreeDays = 0;
  let tenToFifteenDays = 0;
  let overFifteenDays = 0;

  for (const ticket of tickets) {
    const rawDate = ticket?.createddate || ticket?.createdDate;
    if (!rawDate) continue;

    const created = new Date(rawDate);
    if (isNaN(created.getTime())) continue;

    const diffMs = Math.max(0, now.getTime() - created.getTime());
    const diffHours = diffMs / (1000 * 60 * 60);
    const diffDays = diffHours / 24;

    if (diffHours < 24) {
      under24Hours++;
    } else if (diffDays >= 1 && diffDays <= 3) {
      oneToThreeDays++;
    } else if (diffDays >= 10 && diffDays <= 15) {
      tenToFifteenDays++;
    } else if (diffDays > 15) {
      overFifteenDays++;
    }
  }

  return {
    under24Hours,
    oneToThreeDays,
    tenToFifteenDays,
    overFifteenDays,
    total: tickets.length,
  };
}

export default getConsultantAgeingCount;
