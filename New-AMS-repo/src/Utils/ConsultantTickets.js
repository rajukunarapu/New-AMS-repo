import { getConsultantTickets } from "./GetConsultantTickets";

/**
 * Fetch tickets from TicketsAPI and return only records matching
 * the logged-in consultant's module (`userModule` in localStorage).
 */
export async function getConsultantModuleTickets(userModule) {
  const { tickets } = await getConsultantTickets(userModule);
  return {
    data: tickets,
  };
}

export default getConsultantModuleTickets;
