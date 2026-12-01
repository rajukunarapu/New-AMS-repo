import { getNotifications } from "../Services/GetNotifications";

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

export default getModuleLeadNotifications;
