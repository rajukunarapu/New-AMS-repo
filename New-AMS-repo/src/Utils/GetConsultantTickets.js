import { ticketsAPI } from "../Services/TicketsAPI";

/**
 * Fetch all tickets from TicketsAPI without API-side filters and return
 * the tickets & count matching the logged-in user's module (`userModule` in localStorage)
 * against each ticket's `module` property.
 */
export async function getConsultantTickets(userModule) {
  const targetModule = (
    userModule ||
    localStorage.getItem("userModule") ||
    localStorage.getItem("module") ||
    ""
  )
    .trim()
    .toLowerCase();

  const response = await ticketsAPI();
  const allTickets = Array.isArray(response?.data) ? response.data : [];

  if (!targetModule) {
    return { tickets: [], count: 0 };
  }

  const matchedTickets = allTickets.filter((ticket) => {
    const recordModule = String(ticket?.module || "")
      .trim()
      .toLowerCase();
    return recordModule === targetModule;
  });

  return {
    tickets: matchedTickets,
    count: matchedTickets.length,
  };
}

export default getConsultantTickets;
