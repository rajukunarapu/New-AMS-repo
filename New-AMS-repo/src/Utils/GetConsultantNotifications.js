import { getNotifications } from "../Services/GetNotifications";

/**
 * Fetch notifications from GetNotifications API and filter by comparing
 * the logged-in consultant's email against `emailID` on each record.
 */
export async function getConsultantNotifications(userEmail) {
  const targetEmail = (
    userEmail ||
    localStorage.getItem("userEmail") ||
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

  if (!targetEmail) {
    return [];
  }

  return rawList.filter((item) => {
    const recordEmail = String(item?.emailID || "")
      .trim()
      .toLowerCase();
    return recordEmail === targetEmail;
  });
}

export default getConsultantNotifications;
