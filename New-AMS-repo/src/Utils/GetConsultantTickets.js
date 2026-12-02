import { ticketsAPI } from "../Services/TicketsAPI";

const MODULE_ALIASES = {
  "data analytics & ai": ["data analytics & ai", "sap-ai"],
  "sap-btp": ["sap-btp", "sap abap"],
};

export function getAllowedModulesForUser(userModule) {
  const targetModule = (
    userModule ||
    localStorage.getItem("userModule") ||
    localStorage.getItem("module") ||
    ""
  )
    .trim()
    .toLowerCase();

  if (!targetModule) return new Set();

  const aliases = MODULE_ALIASES[targetModule] || [targetModule];
  return new Set(aliases);
}

/**
 * Fetch all tickets from TicketsAPI without API-side filters and return
 * the tickets & count matching the logged-in user's module (`userModule` in localStorage)
 * against each ticket's `module` property (including configured module aliases).
 */
export async function getConsultantTickets(userModule) {
  const allowedModules = getAllowedModulesForUser(userModule);

  const response = await ticketsAPI();
  const allTickets = Array.isArray(response?.data) ? response.data : [];

  if (allowedModules.size === 0) {
    return { tickets: [], count: 0 };
  }

  const matchedTickets = allTickets.filter((ticket) => {
    const recordModule = String(ticket?.module || "")
      .trim()
      .toLowerCase();
    return allowedModules.has(recordModule);
  });

  return {
    tickets: matchedTickets,
    count: matchedTickets.length,
  };
}

export default getConsultantTickets;
