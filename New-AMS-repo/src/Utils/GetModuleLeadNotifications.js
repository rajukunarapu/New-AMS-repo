import { getNotifications } from "../Services/GetNotifications";

const parseReportedDateTs = (dateStr) => {
  if (!dateStr) return 0;
  const s = String(dateStr).trim();
  const dmy = s.match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/);
  if (dmy) {
    const day = parseInt(dmy[1], 10);
    const month = parseInt(dmy[2], 10) - 1;
    const year = parseInt(dmy[3], 10);
    return new Date(year, month, day).getTime();
  }
  const ts = Date.parse(s);
  return isNaN(ts) ? 0 : ts;
};

/**
 * Fetch notifications from GetNotifications API and filter by comparing
 * the logged-in module lead's module (`userModule` in localStorage)
 * against `assignedGroup` on each record.
 */
export async function getModuleLeadNotifications(userModule) {
  const targetModule = (
    userModule ||
    localStorage.getItem("userModule") ||
    localStorage.getItem("module") ||
    ""
  )
    .trim()
    .toLowerCase();

  const response = await getNotifications();
  const rawList = Array.isArray(response?.data)
    ? response.data
    : Array.isArray(response?.data?.data)
    ? response.data.data
    : [];

  if (!targetModule) {
    return [];
  }

  return rawList.filter((item) => {
    const recordGroup = String(item?.assignedGroup || "")
      .trim()
      .toLowerCase();
    return recordGroup === targetModule;
  });
}

/**
 * Return the latest N (default 4) notifications for the logged-in Module Lead's module,
 * sorted by `reportedDate` descending.
 */
export async function getLatestModuleLeadNotifications(limit = 4, userModule) {
  const list = await getModuleLeadNotifications(userModule);
  const sorted = [...list].sort(
    (a, b) => parseReportedDateTs(b?.reportedDate) - parseReportedDateTs(a?.reportedDate)
  );
  return sorted.slice(0, limit);
}

export default getModuleLeadNotifications;
