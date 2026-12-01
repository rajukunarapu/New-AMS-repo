import { getConsultantTickets } from "./GetConsultantTickets";

const formatRelativeTime = (rawDate) => {
  if (!rawDate) return "-";
  const d = new Date(rawDate);
  if (isNaN(d.getTime())) return "-";

  const diffMs = Math.max(0, Date.now() - d.getTime());
  const diffMins = Math.floor(diffMs / (1000 * 60));
  if (diffMins < 1) return "Just now";
  if (diffMins < 60) return `${diffMins}m ago`;

  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `${diffHours}h ago`;

  const diffDays = Math.floor(diffHours / 24);
  if (diffDays <= 30) return `${diffDays}d ago`;

  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const yyyy = d.getFullYear();
  return `${dd}/${mm}/${yyyy}`;
};

/**
 * Get the latest 3 module-wise tickets sorted by `createddate` (descending),
 * using `txnId` descending as a tie-breaker.
 */
export async function getRecentActivityTickets(ticketsInput) {
  let tickets = Array.isArray(ticketsInput) ? ticketsInput : null;
  if (!tickets) {
    const res = await getConsultantTickets();
    tickets = Array.isArray(res?.tickets) ? res.tickets : [];
  }

  const sorted = [...tickets].sort((a, b) => {
    const timeA = new Date(a?.createddate || a?.createdDate || 0).getTime() || 0;
    const timeB = new Date(b?.createddate || b?.createdDate || 0).getTime() || 0;
    if (timeB !== timeA) return timeB - timeA;
    return (Number(b?.txnId) || 0) - (Number(a?.txnId) || 0);
  });

  return sorted.slice(0, 3).map((ticket) => {
    const status = String(ticket?.ticketStatus || "Open").trim();
    const statusLower = status.toLowerCase();
    const isPending =
      statusLower.includes("wca") ||
      statusLower.includes("hold") ||
      statusLower.includes("created") ||
      statusLower.includes("pending");

    return {
      ...ticket,
      timeLabel: formatRelativeTime(ticket?.createddate || ticket?.createdDate),
      statusText: status,
      isAmber: isPending,
      activityTitle: `${ticket?.ticketNo || "-"} · ${ticket?.description || ticket?.typeofTicket || "Ticket"}`,
      activitySub: `${ticket?.clientName || "-"}${ticket?.name ? ` · ${ticket.name}` : ""}`,
    };
  });
}

export default getRecentActivityTickets;
