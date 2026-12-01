import { ticketsAPI } from "../Services/TicketsAPI";

/**
 * Fetch tickets from TicketsAPI and return only records matching
 * the logged-in consultant's module (`userModule` in localStorage).
 */
export async function getConsultantModuleTickets(userModule) {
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
    return { data: [] };
  }

  const matchedTickets = allTickets.filter((ticket) => {
    const recordModule = String(ticket?.module || "")
      .trim()
      .toLowerCase();
    return recordModule === targetModule;
  });

  return {
    data: matchedTickets,
  };
}

export default getConsultantModuleTickets;
