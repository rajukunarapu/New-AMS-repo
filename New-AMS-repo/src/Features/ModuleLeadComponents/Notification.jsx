import React, { useState, useEffect, useMemo } from "react";
import { useLocation } from "react-router-dom";
import { Skeleton } from "@mui/material";
import { getConsultantNotifications } from "../../Utils/GetConsultantNotifications";
import { getModuleLeadNotifications } from "../../Utils/GetModuleLeadNotifications";

const getNotificationId = (item) =>
  `${item?.ticketId || ""}_${item?.ticketStatus || ""}_${item?.reportedDate || ""}_${item?.assignedTo || ""}`;

const readStoredList = (key) => {
  try {
    const raw = localStorage.getItem(key);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
};

const Notification = ({ currentNav, roleName }) => {
  const location = useLocation();
  const p = (location?.pathname || "").toLowerCase();
  const isModuleLead = (roleName && roleName.includes("MODULE LEAD")) || p.includes("modulelead");
  const isConsultant = (roleName && roleName.includes("CONSULTANT")) || p.includes("consultant");
  const isCustomer = (roleName && roleName.includes("CUSTOMER")) || p.includes("customer");
  const isAdmin = (roleName && roleName.includes("ADMIN")) || p.includes("admin");
  const isExecutive = (roleName && roleName.includes("EXECUTIVE")) || p.includes("executive");
  const isSLA = (roleName && roleName.includes("SLA")) || p.includes("sla");

  const resolvedRole =
    roleName ||
    (isModuleLead
      ? "MODULE LEAD"
      : isCustomer
      ? "CUSTOMER"
      : isAdmin
      ? "ADMINISTRATOR"
      : isExecutive
      ? "EXECUTIVE SPONSOR"
      : isSLA
      ? "SLA FRAMEWORK"
      : "CONSULTANT");

  const isNotifications =
    !currentNav?.id ||
    currentNav?.id === "notifications" ||
    (currentNav?.label && currentNav.label.toLowerCase().includes("notification"));

  const labelUpper = (currentNav?.label || "NOTIFICATIONS").toUpperCase();

  const userIdentity = useMemo(() => {
    const email = (localStorage.getItem("userEmail") || "").trim().toLowerCase();
    const mod = (localStorage.getItem("userModule") || localStorage.getItem("module") || "").trim().toLowerCase();
    return isModuleLead ? mod || email || "default" : email || "default";
  }, [isModuleLead]);

  const readStorageKey = `ams_notif_read_${resolvedRole}_${userIdentity}`;
  const deletedStorageKey = `ams_notif_deleted_${resolvedRole}_${userIdentity}`;

  const [activeFilter, setActiveFilter] = useState("all");
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(false);
  const [readIds, setReadIds] = useState(() => readStoredList(readStorageKey));
  const [deletedIds, setDeletedIds] = useState(() => readStoredList(deletedStorageKey));
  const [expandedId, setExpandedId] = useState(null);

  useEffect(() => {
    if (!isNotifications) return;
    if (!isConsultant && !isModuleLead) return;

    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const list = isModuleLead
          ? await getModuleLeadNotifications()
          : await getConsultantNotifications();
        if (!cancelled) {
          setNotifications(Array.isArray(list) ? list : []);
        }
      } catch (err) {
        console.error("Error loading notifications:", err);
        if (!cancelled) setNotifications([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [isNotifications, isConsultant, isModuleLead]);

  const persistReadIds = (next) => {
    setReadIds(next);
    try {
      localStorage.setItem(readStorageKey, JSON.stringify(next));
    } catch {
      // ignore storage errors
    }
    window.dispatchEvent(new CustomEvent("ams-notifications-updated"));
  };

  const persistDeletedIds = (next) => {
    setDeletedIds(next);
    try {
      localStorage.setItem(deletedStorageKey, JSON.stringify(next));
    } catch {
      // ignore storage errors
    }
    window.dispatchEvent(new CustomEvent("ams-notifications-updated"));
  };

  const readSet = useMemo(() => new Set(readIds), [readIds]);
  const deletedSet = useMemo(() => new Set(deletedIds), [deletedIds]);

  const activeNotifications = useMemo(
    () => notifications.filter((item) => !deletedSet.has(getNotificationId(item))),
    [notifications, deletedSet]
  );

  const unreadNotifications = useMemo(
    () => activeNotifications.filter((item) => !readSet.has(getNotificationId(item))),
    [activeNotifications, readSet]
  );

  const displayedNotifications = useMemo(() => {
    if (activeFilter === "unread") return unreadNotifications;
    if (activeFilter === "system") return [];
    return activeNotifications;
  }, [activeFilter, activeNotifications, unreadNotifications]);

  const handleViewNotification = (item) => {
    const id = getNotificationId(item);
    setExpandedId((prev) => (prev === id ? null : id));
    if (!readSet.has(id)) {
      persistReadIds([...readIds, id]);
    }
  };

  const handleDeleteNotification = (e, item) => {
    e.stopPropagation();
    const id = getNotificationId(item);
    if (!deletedSet.has(id)) {
      persistDeletedIds([...deletedIds, id]);
    }
    if (expandedId === id) {
      setExpandedId(null);
    }
  };

  const handleClearAll = () => {
    const allIds = activeNotifications.map(getNotificationId);
    const merged = Array.from(new Set([...deletedIds, ...allIds]));
    persistDeletedIds(merged);
    setExpandedId(null);
  };

  const getPriorityTierClass = (priority) => {
    const pStr = String(priority || "").toLowerCase();
    if (pStr.includes("very high") || pStr.includes("p1")) return "notif-tier-p1";
    if (pStr.includes("high") || pStr.includes("p2")) return "notif-tier-p2";
    if (pStr.includes("medium") || pStr.includes("p3")) return "notif-tier-p3";
    return "notif-tier-p4";
  };

  const getTypeBadgeClass = (type) => {
    const tStr = String(type || "").toLowerCase();
    if (tStr.includes("change")) return "notif-type-cr";
    if (tStr.includes("service")) return "notif-type-sr";
    if (tStr.includes("incident")) return "notif-type-inc";
    return "notif-type-default";
  };

  const getStatusBadgeClass = (status) => {
    const sStr = String(status || "").toLowerCase();
    if (sStr.includes("closed") || sStr.includes("complet")) return "notif-status-done";
    if (sStr.includes("assign") || sStr.includes("inprocess") || sStr.includes("progress")) return "notif-status-active";
    if (sStr.includes("wca") || sStr.includes("hold")) return "notif-status-wait";
    return "notif-status-default";
  };

  return (
    <div className="mlp-other-section" style={{ display: "flex", flexDirection: "column", gap: "16px", width: "100%" }}>
      {/* Breadcrumb Header */}
      <div className="cons-breadcrumb-row">
        <span className="cons-breadcrumb-muted">{resolvedRole}</span>
        <span className="cons-breadcrumb-sep">›</span>
        <span className="cons-breadcrumb-curr">{labelUpper}</span>
      </div>

      <div>
        <h1 className="mlp-page-title" style={{ margin: "0 0 4px", fontSize: "17px", fontWeight: 700, color: "#0f172a" }}>
          {currentNav?.label || "Notifications"}
        </h1>
        <p className="mlp-page-subtitle" style={{ margin: 0, fontSize: "13px", color: "#64748b" }}>
          {isNotifications
            ? "Stay updated with real-time alerts, ticket updates, and system broadcasts."
            : `Showing details and actions for ${currentNav?.label || "this section"}.`}
        </p>
      </div>

      {isNotifications ? (
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: "16px",
            width: "100%",
          }}
        >
          {/* Filter Pills & Clear Action */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "8px",
              borderBottom: "1px solid #e2e8f0",
              paddingBottom: "12px",
              flexWrap: "wrap",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
              {[
                { id: "all", label: "All Notifications", count: activeNotifications.length },
                { id: "unread", label: "Unread", count: unreadNotifications.length },
                // { id: "tickets", label: "Ticket Alerts", count: activeNotifications.length },
                // { id: "system", label: "System", count: 0 },
              ].map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setActiveFilter(f.id)}
                  style={{
                    padding: "6px 14px",
                    borderRadius: "20px",
                    border: activeFilter === f.id ? "1px solid #33557a" : "1px solid #e2e8f0",
                    backgroundColor: activeFilter === f.id ? "#33557a" : "#ffffff",
                    color: activeFilter === f.id ? "#ffffff" : "#64748b",
                    fontSize: "12px",
                    fontWeight: 600,
                    cursor: "pointer",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "6px",
                    transition: "all 0.15s ease",
                  }}
                >
                  <span>{f.label}</span>
                  <span
                    style={{
                      fontSize: "11px",
                      padding: "1px 6px",
                      borderRadius: "10px",
                      backgroundColor: activeFilter === f.id ? "rgba(255,255,255,0.2)" : "#f1f5f9",
                      color: activeFilter === f.id ? "#ffffff" : "#64748b",
                    }}
                  >
                    {f.count}
                  </span>
                </button>
              ))}
            </div>

            {activeNotifications.length > 0 && (
              <button
                type="button"
                onClick={handleClearAll}
                style={{
                  padding: "6px 14px",
                  borderRadius: "8px",
                  border: "1px solid #fecaca",
                  backgroundColor: "#fef2f2",
                  color: "#b91c1c",
                  fontSize: "12px",
                  fontWeight: 600,
                  cursor: "pointer",
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "6px",
                  transition: "all 0.15s ease",
                }}
              >
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="3 6 5 6 21 6" />
                  <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                  <path d="M10 11v6" />
                  <path d="M14 11v6" />
                </svg>
                <span>Clear All</span>
              </button>
            )}
          </div>

          {loading ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} variant="rounded" width="100%" height={86} sx={{ borderRadius: "10px" }} />
              ))}
            </div>
          ) : displayedNotifications.length > 0 ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "10px", width: "100%" }}>
              {displayedNotifications.map((item) => {
                const id = getNotificationId(item);
                const isUnread = !readSet.has(id);
                const isExpanded = expandedId === id;
                const tierClass = getPriorityTierClass(item.priority);
                const typeClass = getTypeBadgeClass(item.typeOfTicket);
                const statusClass = getStatusBadgeClass(item.ticketStatus);

                return (
                  <div
                    key={id}
                    onClick={() => handleViewNotification(item)}
                    role="button"
                    tabIndex={0}
                    className={`notif-card ${tierClass} ${isUnread ? "notif-card-unread" : "notif-card-read"}`}
                  >
                    <div className="notif-card-top">
                      <div className="notif-card-badges">
                        {isUnread && <span title="Unread" className="notif-unread-dot" />}
                        <span className="notif-ticket-pill">
                          {item.ticketId || "-"}
                        </span>
                        {item.clientName && (
                          <span className="notif-client-pill">
                            {item.clientName}
                          </span>
                        )}
                        {item.ticketStatus && (
                          <span className={`notif-status-pill ${statusClass}`}>
                            {item.ticketStatus}
                          </span>
                        )}
                        {item.priority && (
                          <span className={`notif-priority-pill ${tierClass}`}>
                            {item.priority}
                          </span>
                        )}
                        {item.typeOfTicket && (
                          <span className={`notif-type-pill ${typeClass}`}>
                            {item.typeOfTicket}
                          </span>
                        )}
                      </div>

                      <div className="notif-card-right">
                        {item.reportedDate && (
                          <span className="notif-date-text">
                            {item.reportedDate}
                            {item.reportedTime ? ` · ${item.reportedTime}` : ""}
                          </span>
                        )}
                        <button
                          type="button"
                          title="Delete notification"
                          className="notif-delete-btn"
                          onClick={(e) => handleDeleteNotification(e, item)}
                        >
                          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <polyline points="3 6 5 6 21 6" />
                            <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                            <path d="M10 11v6" />
                            <path d="M14 11v6" />
                          </svg>
                        </button>
                      </div>
                    </div>

                    <div className="notif-card-desc">
                      {item.description || "No description provided."}
                    </div>

                    <div className="notif-card-meta">
                      {item.reportedBy && <span>Reported by: <strong>{item.reportedBy}</strong></span>}
                      {item.assignedGroup && <span>Module: <strong>{item.assignedGroup}</strong></span>}
                      {item.assignedTo && <span>Assigned to: <strong>{item.assignedTo}</strong></span>}
                    </div>

                    {isExpanded && (
                      <div className="notif-expanded-panel">
                        <div>
                          <div style={{ fontSize: "10px", fontWeight: 700, color: "#94a3b8", textTransform: "uppercase" }}>Project Type</div>
                          <div style={{ fontWeight: 600, color: "#0f172a" }}>{item.projectType || "-"}</div>
                        </div>
                        <div>
                          <div style={{ fontSize: "10px", fontWeight: 700, color: "#94a3b8", textTransform: "uppercase" }}>Email ID</div>
                          <div style={{ fontWeight: 600, color: "#0f172a" }}>{item.emailID || "-"}</div>
                        </div>
                        <div>
                          <div style={{ fontSize: "10px", fontWeight: 700, color: "#94a3b8", textTransform: "uppercase" }}>Assigned Group</div>
                          <div style={{ fontWeight: 600, color: "#0f172a" }}>{item.assignedGroup || "-"}</div>
                        </div>
                        <div>
                          <div style={{ fontSize: "10px", fontWeight: 700, color: "#94a3b8", textTransform: "uppercase" }}>Status</div>
                          <div style={{ fontWeight: 600, color: "#0f172a" }}>{item.ticketStatus || "-"}</div>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            /* Professional Empty State Card */
            <div
              style={{
                backgroundColor: "#ffffff",
                border: "1px solid #e2e8f0",
                borderRadius: "12px",
                padding: "48px 24px",
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
                textAlign: "center",
                boxShadow: "0 1px 3px rgba(0, 0, 0, 0.02)",
                minHeight: "320px",
              }}
            >
              {/* Bell Icon Circle */}
              <div
                style={{
                  width: "56px",
                  height: "56px",
                  borderRadius: "50%",
                  backgroundColor: "#f0f7ff",
                  border: "1px solid #dbeafe",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  color: "#33557a",
                  marginBottom: "16px",
                }}
              >
                <svg
                  width="26"
                  height="26"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
                  <path d="M13.73 21a2 2 0 0 1-3.46 0" />
                </svg>
              </div>

              <h3
                style={{
                  fontSize: "16px",
                  fontWeight: 700,
                  color: "#0f172a",
                  margin: "0 0 6px",
                }}
              >
                {activeFilter === "unread"
                  ? "No unread notifications"
                  : "Currently you have no notifications"}
              </h3>

              <p
                style={{
                  fontSize: "13px",
                  color: "#64748b",
                  maxWidth: "460px",
                  margin: "0 0 18px",
                  lineHeight: "1.5",
                }}
              >
                You're all caught up! When you receive new ticket assignments, customer replies, SLA warnings, or system updates, they will appear here in real time.
              </p>
            </div>
          )}
        </div>
      ) : (
        <div
          style={{
            backgroundColor: "#ffffff",
            border: "1px solid #e2e8f0",
            borderRadius: "12px",
            padding: "32px 24px",
            boxShadow: "0 1px 3px rgba(0, 0, 0, 0.02)",
          }}
        >
          <p style={{ color: "#64748b", margin: 0, fontSize: "13px" }}>
            Showing content for <strong>{currentNav?.label}</strong>. You can navigate to other options from the left sidebar.
          </p>
        </div>
      )}
    </div>
  );
};

export default Notification;
