import { getConsultantTickets } from "./GetConsultantTickets";
import { getConsultantAgeingCount } from "./GetConsultantAgeingCount";

const isSameLocalDay = (dateA, dateB) =>
  dateA.getFullYear() === dateB.getFullYear() &&
  dateA.getMonth() === dateB.getMonth() &&
  dateA.getDate() === dateB.getDate();

const sortByLatestCreated = (a, b) => {
  const tA = new Date(a?.createddate || a?.createdDate || 0).getTime() || 0;
  const tB = new Date(b?.createddate || b?.createdDate || 0).getTime() || 0;
  if (tB !== tA) return tB - tA;
  return (Number(b?.txnId) || 0) - (Number(a?.txnId) || 0);
};

const formatTimeOrDate = (rawDate) => {
  if (!rawDate) return "-";
  const d = new Date(rawDate);
  if (isNaN(d.getTime())) return "-";
  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const yyyy = d.getFullYear();
  return `${dd}-${mm}-${yyyy}`;
};

/**
 * Fetch module-wise tickets, counts (total & unassigned), ageing buckets,
 * up to 4 tickets created today, and the latest 4 module tickets for My Work.
 */
export async function getModuleLeadTeamTickets() {
  const userModule =
    localStorage.getItem("userModule") ||
    localStorage.getItem("module") ||
    "";

  const result = await getConsultantTickets(userModule);
  const tickets = Array.isArray(result?.tickets) ? result.tickets : [];
  const unassignedCount = tickets.filter(
    (ticket) => !ticket?.name || String(ticket.name).trim() === ""
  ).length;
  const ageingCounts = await getConsultantAgeingCount(tickets);

  const today = new Date();
  const todayTickets = tickets
    .filter((ticket) => {
      const raw = ticket?.createddate || ticket?.createdDate;
      if (!raw) return false;
      const d = new Date(raw);
      return !isNaN(d.getTime()) && isSameLocalDay(d, today);
    })
    .sort(sortByLatestCreated)
    .slice(0, 4)
    .map((ticket) => {
      const d = new Date(ticket?.createddate || ticket?.createdDate);
      const hh = String(d.getHours()).padStart(2, "0");
      const mm = String(d.getMinutes()).padStart(2, "0");
      const statusLower = String(ticket?.ticketStatus || "").trim().toLowerCase();
      const isPending =
        !ticket?.name ||
        String(ticket.name).trim() === "" ||
        statusLower.includes("created") ||
        statusLower.includes("wca") ||
        statusLower.includes("hold");

      return {
        ...ticket,
        time: `${hh}:${mm}`,
        title: `${ticket?.ticketNo || "-"} · ${ticket?.description || ticket?.remarks || ticket?.typeofTicket || "Ticket"}`,
        detail: `${ticket?.clientName || "-"}${ticket?.name ? ` · ${ticket.name}` : " · Unassigned"}`,
        color: isPending ? "amber" : "green",
      };
    });

  const latestMyWorkTickets = [...tickets]
    .sort(sortByLatestCreated)
    .slice(0, 4)
    .map((ticket) => ({
      ...ticket,
      time: formatTimeOrDate(ticket?.createddate || ticket?.createdDate),
    }));

  return {
    tickets,
    count: result?.count ?? tickets.length,
    unassignedCount,
    ageingCounts,
    todayTickets,
    latestMyWorkTickets,
  };
}

export default getModuleLeadTeamTickets;
