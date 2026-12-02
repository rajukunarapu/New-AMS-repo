import { getConsultantTickets } from "./GetConsultantTickets";

/**
 * Fetch tickets from TicketsAPI and return only records matching
 * the logged-in module lead's module (`userModule` in localStorage).
 */
export async function getModuleLeadModuleTickets(userModule) {
  const { tickets } = await getConsultantTickets(userModule);
  return {
    data: tickets,
  };
}

export default getModuleLeadModuleTickets;
