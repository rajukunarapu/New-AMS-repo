import React, { useState, useEffect, useCallback } from "react";
import { useLocation } from "react-router-dom";
import {
  Alert,
  Skeleton,
  LinearProgress,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  IconButton,
  Snackbar,
  Select,
  MenuItem,
  FormControl,
} from "@mui/material";
import VisibilityOutlined from "@mui/icons-material/VisibilityOutlined";
import DownloadOutlined from "@mui/icons-material/DownloadOutlined";
import CloseIcon from "@mui/icons-material/Close";
import InsertDriveFileOutlined from "@mui/icons-material/InsertDriveFileOutlined";
import { GetScreenshotAPI } from "../../Services/GetScreenshotAPI";
import { getDeliveryWorkflowAPI } from "../../Services/GetDeliveryWorkflowAPI";

const muiSelectEnabledSx = {
  width: "100%",
  minWidth: 0,
  maxWidth: "100%",
  height: "38px",
  fontSize: "12.5px",
  fontFamily: "inherit",
  color: "#0f172a",
  backgroundColor: "#ffffff",
  borderRadius: "12px",
  boxShadow: "0 1px 2px rgba(0, 0, 0, 0.04)",
  "& .MuiOutlinedInput-notchedOutline": {
    borderColor: "#cbd5e1 !important",
    transition: "all 0.15s ease",
  },
  "&:hover .MuiOutlinedInput-notchedOutline": {
    borderColor: "#94a3b8 !important",
  },
  "&.Mui-focused .MuiOutlinedInput-notchedOutline": {
    borderColor: "#043329 !important",
    borderWidth: "1.5px",
  },
  "& .MuiSelect-select": {
    padding: "8px 36px 8px 12px !important",
    paddingRight: "36px !important",
    fontSize: "12.5px",
    display: "block !important",
    alignItems: "center",
    color: "#0f172a",
    overflow: "hidden !important",
    textOverflow: "ellipsis !important",
    whiteSpace: "nowrap !important",
    textAlign: "left",
    minWidth: 0,
    width: "100%",
    boxSizing: "border-box",
  },
  "& .MuiSelect-icon": {
    color: "#64748b",
    right: "8px",
  },
};

const menuProps = {
  slotProps: {
    paper: {
      sx: {
        borderRadius: "6px",
        boxShadow: "0 4px 16px rgba(0,0,0,0.12)",
        maxHeight: 260,
        "& .MuiMenuItem-root": {
          fontSize: "12px",
          minHeight: "32px",
          padding: "6px 12px",
          transition: "background-color 0.15s ease",
          "&.Mui-selected": {
            backgroundColor: "#f1f5f9",
            fontWeight: 600,
          },
          "&.Mui-selected:hover": {
            backgroundColor: "#e2e8f0",
          },
          "&:hover": {
            backgroundColor: "#f8fafc",
          },
        },
      },
    },
  },
};

const STEP_DOC_TYPES = [
  "Ticket ACK",
  "BRD",
  "BUD",
  "FS",
  "TS",
  "CONFIG",
  "TEST INTERNAL",
  "U. MANUAL",
  "SUBMISSION",
  "VA",
];

const TicketDetailsPage = ({
  filteredTickets,
  visibleTickets,
  visibleCount,
  setVisibleCount,
  selectedTicketIdx,
  selectedTicket,
  handleSelectTicket,
  loadingTickets,
  formatPriorityCode,
  getPriorityClass,
  aiPanelOn,
  setAiPanelOn,
  employees,
  uniqueStatuses,
  uniquePriorities,
  assignTo,
  setAssignTo,
  assignStatus,
  setAssignStatus,
  assignPriority,
  setAssignPriority,
  assignTypeOfTicket,
  setAssignTypeOfTicket,
  workNote,
  setWorkNote,
  showReviewBox,
  setShowReviewBox,
  handleReviewChangeClick,
  handleConfirmAndWrite,
  isSubmitting,
  alertOpen,
  alertType,
  alertMessage,
  handleAlertClose,
  pendingCount,
  selectedPriorityCode,
  toPriorityPayloadString,
  searchText,
  showAssignUpdateCard = true,
  roleName,
  tabName,
}) => {
  const location = useLocation();
  const isModuleLead = (roleName && roleName.includes("MODULE LEAD")) || (location?.pathname || "").toLowerCase().includes("modulelead");
  const currentRoleLabel = roleName || (isModuleLead ? "MODULE LEAD" : "CONSULTANT");
  const currentTabLabel = tabName || (isModuleLead ? "TICKET DETAILS" : "MY TICKET DETAILS");
  const [screenshotData, setScreenshotData] = useState(null);
  const [loadingScreenshot, setLoadingScreenshot] = useState(false);
  const [previewModalOpen, setPreviewModalOpen] = useState(false);
  const [workflowCompletedCount, setWorkflowCompletedCount] = useState(0);
  const [loadingWorkflowSteps, setLoadingWorkflowSteps] = useState(false);

  // Toast notification for upcoming/unimplemented features
  const [toastOpen, setToastOpen] = useState(false);
  const [toastMessage, setToastMessage] = useState("");

  const handleFeatureNotImplemented = () => {
    setToastMessage("This feature is not implemented yet.");
    setToastOpen(true);
  };

  const fetchScreenshot = useCallback(async (ticketId) => {
    if (!ticketId) {
      setScreenshotData(null);
      return;
    }
    setLoadingScreenshot(true);
    try {
      const res = await GetScreenshotAPI(ticketId);
      if (res) {
        setScreenshotData(res);
      } else {
        setScreenshotData(null);
      }
    } catch (err) {
      console.error("Error fetching ticket screenshot:", err);
      setScreenshotData({
        success: false,
        screenshot: null,
        message: "No screen shot found for this ticket",
      });
    } finally {
      setLoadingScreenshot(false);
    }
  }, []);

  const fetchWorkflowSteps = useCallback(async (ticketId) => {
    if (!ticketId) {
      setWorkflowCompletedCount(0);
      return;
    }
    setLoadingWorkflowSteps(true);
    try {
      const res = await getDeliveryWorkflowAPI(ticketId);
      if (res && res.data) {
        let stepsData = [];
        if (Array.isArray(res.data)) {
          stepsData = res.data;
        } else if (res.data.steps && Array.isArray(res.data.steps)) {
          stepsData = res.data.steps;
        } else if (res.data.data && Array.isArray(res.data.data)) {
          stepsData = res.data.data;
        }

        let count = 0;
        STEP_DOC_TYPES.forEach((docType) => {
          const matching = stepsData.some(
            (s) =>
              s &&
              s.documentType &&
              String(s.documentType).trim().toLowerCase() === docType.trim().toLowerCase()
          );
          if (matching) {
            count++;
          }
        });
        setWorkflowCompletedCount(count);
      } else {
        setWorkflowCompletedCount(0);
      }
    } catch (err) {
      console.error("Error fetching workflow steps in TicketDetailsPage:", err);
      setWorkflowCompletedCount(0);
    } finally {
      setLoadingWorkflowSteps(false);
    }
  }, []);

  useEffect(() => {
    const tId = selectedTicket?.ticketNo || selectedTicket?.txnId;
    if (tId) {
      fetchScreenshot(tId);
      fetchWorkflowSteps(tId);
    } else {
      setScreenshotData(null);
      setWorkflowCompletedCount(0);
    }
  }, [selectedTicket?.ticketNo, selectedTicket?.txnId, fetchScreenshot, fetchWorkflowSteps]);

  const handleCardClick = (idx, ticket) => {
    if (handleSelectTicket) {
      handleSelectTicket(idx, ticket);
    }
    const tId = ticket?.ticketNo || ticket?.txnId;
    if (tId) {
      fetchScreenshot(tId);
      fetchWorkflowSteps(tId);
    }
  };

  const getScreenshotDataUrl = (data) => {
    if (!data || !data.screenshot) return "";
    const raw = String(data.screenshot).trim();
    if (raw.startsWith("data:")) return raw;
    const mime = data.contentType || "image/png";
    return `data:${mime};base64,${raw}`;
  };

  const handleDownloadScreenshot = () => {
    if (!screenshotData?.screenshot) return;
    const dataUrl = getScreenshotDataUrl(screenshotData);
    const link = document.createElement("a");
    link.href = dataUrl;
    link.download =
      screenshotData.fileName ||
      `Ticket_${selectedTicket?.ticketNo || "screenshot"}.png`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const availablePriorities = React.useMemo(() => {
    if (!uniquePriorities || uniquePriorities.length === 0) return [];
    const type = (assignTypeOfTicket || "").toLowerCase().trim();
    if (type.includes("change")) {
      return uniquePriorities.filter(
        (p) => (p.code || formatPriorityCode(p.name || "")).toUpperCase() === "P4"
      );
    }
    if (type.includes("incident")) {
      return uniquePriorities.filter((p) => {
        const code = (p.code || formatPriorityCode(p.name || "")).toUpperCase();
        return code === "P1" || code === "P2" || code === "P3";
      });
    }
    if (type.includes("service")) {
      return uniquePriorities.filter((p) => {
        const code = (p.code || formatPriorityCode(p.name || "")).toUpperCase();
        return code === "P2" || code === "P3" || code === "P4";
      });
    }
    return uniquePriorities;
  }, [uniquePriorities, assignTypeOfTicket, formatPriorityCode]);

  const handleTypeOfRequestChange = (newType) => {
    if (setAssignTypeOfTicket) {
      setAssignTypeOfTicket(newType);
    }
    const type = (newType || "").toLowerCase().trim();
    const currCode = formatPriorityCode(assignPriority).toUpperCase();

    if (type.includes("change")) {
      const p4 = uniquePriorities.find(
        (p) => (p.code || formatPriorityCode(p.name || "")).toUpperCase() === "P4"
      );
      if (setAssignPriority) setAssignPriority(p4 ? p4.name : "Low");
    } else if (type.includes("incident")) {
      if (currCode === "P4" || !["P1", "P2", "P3"].includes(currCode)) {
        const p3 = uniquePriorities.find(
          (p) => (p.code || formatPriorityCode(p.name || "")).toUpperCase() === "P3"
        );
        if (setAssignPriority) setAssignPriority(p3 ? p3.name : "Medium");
      }
    } else if (type.includes("service")) {
      if (currCode === "P1" || !["P2", "P3", "P4"].includes(currCode)) {
        const p3 = uniquePriorities.find(
          (p) => (p.code || formatPriorityCode(p.name || "")).toUpperCase() === "P3"
        );
        if (setAssignPriority) setAssignPriority(p3 ? p3.name : "Medium");
      }
    }
  };
  return (
    <>
      {/* ── Ticket Details Page ── */}
      {/* Breadcrumb */}
      <div className="cons-breadcrumb-row">
        <span className="cons-breadcrumb-muted">{currentRoleLabel}</span>
        <span className="cons-breadcrumb-sep">›</span>
        <span className="cons-breadcrumb-curr">{currentTabLabel}</span>
      </div>
      <h1 className="mlp-page-title">{isModuleLead ? "Ticket Details" : "My Ticket Details"}</h1>
      {/* <p className="mlp-page-subtitle">
        Four advisory actions. Every output is validated, carries a confidence score and its evidence — accept, edit or reject.
      </p> */}

      {/* ALL TICKETS Section with Show More Button at Beginning */}
      <div className="mlp-tickets-header" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "10px" }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: "8px" }}>
          <span className="mlp-tickets-section-label">All tickets</span>
          <span className="mlp-tickets-count">
            {loadingTickets
              ? "Loading tickets..."
              : `${Math.min(visibleCount, filteredTickets.length)} of ${filteredTickets.length || 0} tickets`}
          </span>
        </div>

        {/* Show More Button at the beginning */}
        {!loadingTickets && visibleCount < filteredTickets.length && (
          <button
            type="button"
            className="mlp-show-more-btn"
            onClick={() => setVisibleCount((prev) => prev + 20)}
            style={{ padding: "5px 14px", fontSize: "11.5px" }}
          >
            <span>Show More</span>
            <span>({filteredTickets.length - visibleCount} Remaining)</span>
          </button>
        )}
      </div>

      {/* Horizontal Ticket Cards Scroll / Skeleton Loader */}
      {loadingTickets ? (
        <div className="mlp-ticket-cards-scroll">
          {[1, 2, 3, 4, 5, 6, 7].map((sk) => (
            <div
              key={sk}
              className="mlp-ticket-card"
              style={{
                minWidth: 215,
                maxWidth: 230,
                minHeight: 108,
                cursor: "default",
                opacity: 0.85,
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
                padding: "10px 14px",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                  <Skeleton variant="circular" width={18} height={18} />
                  <Skeleton variant="text" width={60} height={14} />
                </div>
                <Skeleton variant="rounded" width={32} height={18} sx={{ borderRadius: "999px" }} />
              </div>
              <Skeleton variant="text" width={100} height={22} sx={{ margin: "2px 0" }} />
              <Skeleton variant="text" width="70%" height={14} />
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", borderTop: "1px solid #f1f5f9", paddingTop: "4px" }}>
                <Skeleton variant="text" width={55} height={14} />
                <Skeleton variant="text" width={45} height={14} />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="mlp-ticket-cards-scroll">
          {visibleTickets.map((ticket, idx) => {
            const pCode = formatPriorityCode(ticket.priority);
            const isCardSelected = selectedTicket && String(selectedTicket.ticketNo).toLowerCase() === String(ticket.ticketNo).toLowerCase();
            return (
              <div
                key={ticket.ticketNo || idx}
                className={`mlp-ticket-card ${isCardSelected ? "selected" : ""}`}
                onClick={() => handleCardClick(idx, ticket)}
              >
                {/* Top Row: Icon bubble + Label on left, Priority Pill on right */}
                <div className="mlp-tc-top-row">
                  <div className="mlp-tc-top-left">
                    <div className="mlp-tc-icon-bubble">
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                        <circle cx="12" cy="7" r="4" />
                      </svg>
                    </div>
                    <span className="mlp-tc-label">My Ticket</span>
                  </div>
                  <span className={`mlp-tc-pill-badge ${getPriorityClass(ticket.priority)}`}>
                    {pCode || "P4"}
                  </span>
                </div>

                {/* Middle Row: Big Ticket No */}
                <div className="mlp-tc-body-row">
                  <span className="mlp-tc-big-no">{ticket.ticketNo || ""}</span>
                </div>

                {/* Description Row */}
                <div className="mlp-tc-desc-row" title={ticket.description || "—"}>
                  {ticket.description || "—"}
                </div>

                {/* Footer Row: Status Pill on left, Module tag on right */}
                <div className="mlp-tc-footer-row">
                  <div className="mlp-tc-status-pill">
                    <span className="mlp-tc-status-dot" />
                    <span className="mlp-tc-status-text">{ticket.ticketStatus || "Assigned"}</span>
                  </div>
                  <span className="mlp-tc-module-tag" title={ticket.module || "SAP-AI"}>
                    {ticket.module || "SAP-AI"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Sub-bar Pills Row / Skeleton Loader */}
      {loadingTickets ? (
        <div className="mlp-ticket-subbar" style={{ opacity: 0.85 }}>
          <div className="mlp-ticket-subbar-left" style={{ display: "flex", gap: "8px", alignItems: "center" }}>
            <Skeleton variant="rounded" width={40} height={24} sx={{ borderRadius: "999px" }} />
            <Skeleton variant="rounded" width={75} height={24} sx={{ borderRadius: "999px" }} />
            <Skeleton variant="rounded" width={65} height={24} sx={{ borderRadius: "999px" }} />
            <Skeleton variant="rounded" width={70} height={24} sx={{ borderRadius: "999px" }} />
            <Skeleton variant="text" width={120} height={20} />
            <Skeleton variant="text" width={110} height={20} />
          </div>
          <div className="mlp-ticket-subbar-right" style={{ display: "flex", gap: "8px", alignItems: "center" }}>
            <Skeleton variant="text" width={80} height={20} />
            <Skeleton variant="rounded" width={36} height={20} sx={{ borderRadius: "10px" }} />
          </div>
        </div>
      ) : selectedTicket ? (
        <div className="mlp-ticket-subbar">
          <div className="mlp-ticket-subbar-left">
            <span className="mlp-subbar-pill">{selectedPriorityCode}</span>
            <span className="mlp-subbar-pill">{selectedTicket.ticketStatus || "-"}</span>
            <span className="mlp-subbar-pill">{selectedTicket.module || "-"}</span>
            <span className="mlp-subbar-pill mlp-subbar-ticket-type">
              {selectedTicket.typeofTicket ||
                selectedTicket.typeOfTicket ||
                selectedTicket.typeof_ticket ||
                selectedTicket.ticketType ||
                selectedTicket.type ||
                "-"}
            </span>
            <span className="mlp-subbar-text">
              {selectedTicket.clientName || "-"}
            </span>
            <span className="mlp-subbar-delivery">
              Delivery {workflowCompletedCount} of 10
            </span>
          </div>

          <div className="mlp-ticket-subbar-right">
            <span>AI help panel</span>
            <div
              className={`mlp-toggle-switch ${aiPanelOn ? "on" : "off"}`}
              onClick={() => setAiPanelOn(!aiPanelOn)}
            />
            <span style={{ fontWeight: 600 }}>{aiPanelOn ? "On" : "Off"}</span>
          </div>
        </div>
      ) : null}

      {/* Main Grid: Loading Skeleton vs Real Content vs Empty state */}
      {loadingTickets ? (
        <div className={`mlp-td-main-grid ${aiPanelOn ? "" : "full-width"}`}>
          {/* Left Column Skeletons */}
          <div className="mlp-td-left-col">
            {/* Card 1: Overview Skeleton */}
            <div className="mlp-td-card">
              <Skeleton variant="text" width="50%" height={28} sx={{ marginBottom: 1 }} />
              <div className="mlp-td-divider" />
              <div className="mlp-td-overview-grid">
                {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => (
                  <div key={i} className="mlp-td-field">
                    <Skeleton variant="text" width="40%" height={14} />
                    <Skeleton variant="text" width="75%" height={20} />
                  </div>
                ))}
              </div>
              <div className="mlp-td-sla-box" style={{ marginTop: 16 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <Skeleton variant="text" width={30} height={18} />
                  <Skeleton variant="rounded" width="60%" height={12} sx={{ borderRadius: 2 }} />
                  <Skeleton variant="text" width={140} height={16} />
                </div>
              </div>
            </div>

            {/* Card 2: Documents Skeleton */}
            <div className="mlp-td-card">
              <div className="mlp-td-card-header">
                <Skeleton variant="text" width="35%" height={22} />
              </div>
              <div style={{ border: "1px solid #e2e8f0", borderRadius: 4, padding: "12px 16px", display: "flex", alignItems: "center", gap: 12 }}>
                <Skeleton variant="rectangular" width={44} height={44} sx={{ borderRadius: 1 }} />
                <div style={{ flex: 1 }}>
                  <Skeleton variant="text" width="40%" height={18} />
                  <Skeleton variant="text" width="25%" height={14} />
                </div>
                <Skeleton variant="rounded" width={70} height={30} />
              </div>
            </div>

            {/* Card 3: Evidence Skeleton */}
            <div className="mlp-td-card">
              <div className="mlp-td-card-header">
                <Skeleton variant="text" width="40%" height={22} />
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 12, marginBottom: 14 }}>
                {[1, 2, 3, 4, 5].map((i) => (
                  <div key={i}>
                    <Skeleton variant="text" width="60%" height={14} />
                    <Skeleton variant="text" width="80%" height={20} />
                  </div>
                ))}
              </div>
              <Skeleton variant="rounded" width="100%" height={80} sx={{ borderRadius: 1, marginBottom: 2 }} />
            </div>

            {/* Card 4: Conversation Skeleton */}
            <div className="mlp-td-card">
              <Skeleton variant="text" width="30%" height={22} sx={{ marginBottom: 2 }} />
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <Skeleton variant="rounded" width="100%" height={56} sx={{ borderRadius: 1 }} />
                <Skeleton variant="rounded" width="100%" height={56} sx={{ borderRadius: 1 }} />
              </div>
            </div>

            {/* Card 5: Assign and Update Skeleton */}
            {showAssignUpdateCard && (
              <div className="mlp-td-card">
                <Skeleton variant="text" width="45%" height={24} sx={{ marginBottom: 1 }} />
                <Skeleton variant="text" width="80%" height={16} sx={{ marginBottom: 2 }} />
                <div className="mlp-td-form-grid">
                  {[1, 2, 3, 4].map((i) => (
                    <div key={i} className="mlp-td-form-field">
                      <Skeleton variant="text" width="40%" height={14} />
                      <Skeleton variant="rounded" width="100%" height={38} sx={{ borderRadius: 1 }} />
                    </div>
                  ))}
                </div>
                <Skeleton variant="rounded" width="100%" height={70} sx={{ borderRadius: 1, marginBottom: 2 }} />
                <div style={{ display: "flex", gap: 10 }}>
                  <Skeleton variant="rounded" width={120} height={34} sx={{ borderRadius: 1 }} />
                  <Skeleton variant="rounded" width={160} height={34} sx={{ borderRadius: 1 }} />
                </div>
              </div>
            )}
          </div>

          {/* Right Column Skeletons (if aiPanelOn) */}
          {aiPanelOn && (
            <div className="mlp-td-right-col">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="mlp-ai-card">
                  <div className="mlp-ai-header">
                    <Skeleton variant="text" width="50%" height={20} />
                    <Skeleton variant="rounded" width={60} height={16} sx={{ borderRadius: 1 }} />
                  </div>
                  <Skeleton variant="text" width="90%" height={14} />
                  <Skeleton variant="text" width="70%" height={14} sx={{ marginBottom: 1.5 }} />
                  {i > 1 && (
                    <Skeleton variant="rounded" width={140} height={30} sx={{ borderRadius: 1 }} />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ) : selectedTicket ? (
        <div className={`mlp-td-main-grid ${aiPanelOn ? "" : "full-width"}`}>
          {/* ── LEFT COLUMN (6 Cards) ── */}
          <div className="mlp-td-left-col">
            {/* Card 1: Ticket Overview */}
            <div className="mlp-td-card">
              <h2 className="mlp-td-overview-name">
                {loadingScreenshot ? (
                  <Skeleton variant="text" width="60%" height={30} />
                ) : (
                  (screenshotData?.description && screenshotData.description.trim()) ||
                  selectedTicket.description ||
                  "NA"
                )}
              </h2>
              <div className="mlp-td-divider" />

              <div className="mlp-td-overview-grid">
                <div className="mlp-td-field">
                  <span className="mlp-td-label">TICKET</span>
                  <span className="mlp-td-value mlp-td-ticket-badge">{selectedTicket.ticketNo}</span>
                </div>
                <div className="mlp-td-field">
                  <span className="mlp-td-label">CUSTOMER</span>
                  <span className="mlp-td-value">{selectedTicket.clientName || "-"}</span>
                </div>
                <div className="mlp-td-field">
                  <span className="mlp-td-label">MODULE</span>
                  <span className="mlp-td-value mlp-td-module-badge">{selectedTicket.module || "-"}</span>
                </div>

                <div className="mlp-td-field">
                  <span className="mlp-td-label">RAISED ON</span>
                  <span className="mlp-td-value">
                    {selectedTicket.createddate
                      ? new Date(selectedTicket.createddate).toLocaleString("en-GB", {
                          day: "2-digit",
                          month: "short",
                          year: "numeric",
                          hour: "2-digit",
                          minute: "2-digit",
                        })
                      : "26 Aug 2024, 18:38"}
                  </span>
                </div>
                <div className="mlp-td-field">
                  <span className="mlp-td-label">TICKET RAISED BY</span>
                  <span className="mlp-td-value">
                    {selectedTicket.createdname || "-"}
                  </span>
                </div>
                <div className="mlp-td-field">
                  <span className="mlp-td-label">ASSIGNED CONSULTANT</span>
                  <span className="mlp-td-value">
                    {selectedTicket.name || "-"}
                  </span>
                </div>

                <div className="mlp-td-field">
                  <span className="mlp-td-label">PRIORITY</span>
                  <span
                    className={`mlp-td-value mlp-td-priority-badge priority-${String(
                      selectedTicket.priority || ""
                    )
                      .toLowerCase()
                      .trim()}`}
                  >
                    {selectedTicket.priority || "-"}
                  </span>
                </div>
                <div className="mlp-td-field">
                  <span className="mlp-td-label">SOURCE CHANNEL</span>
                  <span className="mlp-td-value mlp-td-channel-value">{selectedTicket.createdEmails || "—"}</span>
                </div>
                <div className="mlp-td-field">
                  <span className="mlp-td-label">TICKET STATUS</span>
                  <span
                    className={`mlp-td-value mlp-td-status-badge status-${String(
                      selectedTicket.ticketStatus || ""
                    )
                      .toLowerCase()
                      .trim()
                      .replace(/\s+/g, "-")}`}
                  >
                    {selectedTicket.ticketStatus || "-"}
                  </span>
                </div>
              </div>

              {/* SLA & Policy Section */}
              <div className="mlp-td-sla-box">
                <div className="mlp-td-sla-row">
                  <span className="mlp-td-sla-title">SLA</span>
                  <div className="mlp-td-sla-track">
                    <div
                      className="mlp-td-sla-fill"
                      style={{
                        width: `${(workflowCompletedCount / 10) * 100}%`,
                        transition: "width 0.4s ease",
                      }}
                    />
                  </div>
                  <span className="mlp-td-sla-text">
                    {loadingWorkflowSteps
                      ? "Loading steps..."
                      : `Delivery ${workflowCompletedCount} of 10 completed`}
                  </span>
                </div>

                <p className="mlp-td-policy-text">
                  {/* Scope bound to Aabalat Fine Oil at sign-in. Audit correlation ID: aab-20240826-2608266. Runtime policy: ENFORCE_ALL. */}
                </p>
              </div>
            </div>

            {/* Card 2: Documents on this ticket */}
            <div className="mlp-td-card">
              <div className="mlp-td-card-header">
                <h3 className="mlp-td-card-title">Documents on this ticket</h3>
                <span className="mlp-td-card-meta" style={{ fontSize: 11, color: "#64748b" }}>
                  FS · Technical Design · Test Scripts — attached on acceptance
                </span>
              </div>

              <div
                style={{
                  border: "1px dashed #cbd5e1",
                  borderRadius: "4px",
                  padding: "12px 16px",
                  margin: "6px 0 12px",
                  fontSize: "12px",
                  color: "#64748b",
                  lineHeight: "1.5",
                  backgroundColor: "#fafbfc",
                }}
              >
                Only the acknowledgement email sent to the customer, below. Accepting an AI-drafted FS, Technical Design or Test Script in the delivery workflow attaches it here as a version on the ticket.
              </div>

              {loadingScreenshot ? (
                <div
                  style={{
                    border: "1px solid #e2e8f0",
                    borderRadius: "4px",
                    padding: "14px 16px",
                    backgroundColor: "#ffffff",
                    display: "flex",
                    flexDirection: "column",
                    gap: "6px",
                  }}
                >
                  <Skeleton variant="text" width="45%" height={22} />
                  <Skeleton variant="text" width="25%" height={16} />
                </div>
              ) : screenshotData?.screenshot ? (
                <div
                  style={{
                    border: "1px solid #e2e8f0",
                    borderRadius: "4px",
                    padding: "12px 16px",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    backgroundColor: "#ffffff",
                    flexWrap: "wrap",
                    gap: "10px",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: "12px", minWidth: "200px", flex: 1 }}>
                    <div
                      onClick={() => setPreviewModalOpen(true)}
                      style={{
                        width: 44,
                        height: 44,
                        borderRadius: 4,
                        border: "1px solid #cbd5e1",
                        overflow: "hidden",
                        cursor: "pointer",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        backgroundColor: "#f8fafc",
                        flexShrink: 0,
                      }}
                      title="Click to view full screenshot"
                    >
                      <img
                        src={getScreenshotDataUrl(screenshotData)}
                        alt={screenshotData?.fileName || "Screenshot"}
                        style={{ width: "100%", height: "100%", objectFit: "cover" }}
                      />
                    </div>

                    <div style={{ display: "flex", flexDirection: "column", gap: "3px", overflow: "hidden" }}>
                      <span
                        style={{
                          fontSize: "12.5px",
                          fontWeight: 600,
                          color: "#1e40af",
                          cursor: "pointer",
                          wordBreak: "break-all",
                        }}
                        onClick={() => setPreviewModalOpen(true)}
                        title={screenshotData?.fileName || "Screenshot"}
                      >
                        {screenshotData?.fileName || `Ticket_${selectedTicket?.ticketNo || "-"}.png`}
                      </span>
                      <span style={{ fontSize: "11px", color: "#64748b" }}>
                        {screenshotData?.contentType ? `Attachment · ${screenshotData.contentType}` : "Screenshot attachment"}
                      </span>
                    </div>
                  </div>

                  {/* Action buttons: View and Download */}
                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <button
                      type="button"
                      onClick={() => setPreviewModalOpen(true)}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "5px",
                        backgroundColor: "#f8fafc",
                        color: "#1e293b",
                        border: "1px solid #cbd5e1",
                        borderRadius: "4px",
                        padding: "6px 12px",
                        fontSize: "11.5px",
                        fontWeight: 600,
                        cursor: "pointer",
                        transition: "all 0.15s ease",
                      }}
                      title="View screenshot preview"
                    >
                      <VisibilityOutlined style={{ fontSize: "16px", color: "#475569" }} />
                      View
                    </button>
                    <button
                      type="button"
                      onClick={handleDownloadScreenshot}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "5px",
                        backgroundColor: "#15803d",
                        color: "#ffffff",
                        border: "none",
                        borderRadius: "4px",
                        padding: "6px 14px",
                        fontSize: "11.5px",
                        fontWeight: 600,
                        cursor: "pointer",
                        transition: "all 0.15s ease",
                      }}
                      title="Download screenshot file"
                    >
                      <DownloadOutlined style={{ fontSize: "16px" }} />
                      Download
                    </button>
                  </div>
                </div>
              ) : (
                <div
                  style={{
                    border: "1px solid #e2e8f0",
                    borderRadius: "4px",
                    padding: "12px 16px",
                    display: "flex",
                    alignItems: "center",
                    gap: "12px",
                    backgroundColor: "#ffffff",
                  }}
                >
                  <div
                    style={{
                      width: 40,
                      height: 40,
                      borderRadius: 4,
                      border: "1px solid #e2e8f0",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      backgroundColor: "#f8fafc",
                      color: "#94a3b8",
                      flexShrink: 0,
                    }}
                  >
                    <InsertDriveFileOutlined fontSize="small" />
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                    <span style={{ fontSize: "12.5px", fontWeight: 500, color: "#64748b" }}>
                      {screenshotData?.message || "No screen shot found for this ticket"}
                    </span>
                  </div>
                </div>
              )}

              <div style={{ marginTop: "14px" }}>
                {/* <button
                  type="button"
                  style={{
                    backgroundColor: "#334155",
                    color: "#ffffff",
                    border: "none",
                    borderRadius: "4px",
                    padding: "7px 14px",
                    fontSize: "12px",
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  All documents shared
                </button> */}
                <p style={{ fontSize: "11px", color: "#94a3b8", margin: "6px 0 0" }}>
                  Documents go out together with the customer reply and stay on the ticket as reference and history.
                </p>
              </div>
            </div>

            {/* Card 3: Reported error and evidence */}
            <div className="mlp-td-card">
              <div className="mlp-td-card-header">
                <h3 className="mlp-td-card-title">Reported error and evidence</h3>
                <span className="mlp-td-card-meta" style={{ fontSize: 11, color: "#64748b" }}>
                  {/* received 50h ago at support@noevatic.com */}
                </span>
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(5, 1fr)",
                  gap: "12px",
                  marginBottom: "12px",
                }}
              >
                <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                  <span style={{ fontSize: "10px", fontWeight: 600, color: "#94a3b8", textTransform: "uppercase" }}>ERROR CODE</span>
                  <span style={{ fontSize: "12px", fontWeight: 500, color: "#1e293b" }}>-</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                  <span style={{ fontSize: "10px", fontWeight: 600, color: "#94a3b8", textTransform: "uppercase" }}>TRANSACTION</span>
                  <span style={{ fontSize: "12px", fontWeight: 500, color: "#1e293b" }}>-</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                  <span style={{ fontSize: "10px", fontWeight: 600, color: "#94a3b8", textTransform: "uppercase" }}>SYSTEM · CLIENT</span>
                  <span style={{ fontSize: "12px", fontWeight: 600, color: "#0f172a" }}>-</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                  <span style={{ fontSize: "10px", fontWeight: 600, color: "#94a3b8", textTransform: "uppercase" }}>USERS AFFECTED</span>
                  <span style={{ fontSize: "12px", fontWeight: 500, color: "#1e293b" }}>-</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                  <span style={{ fontSize: "10px", fontWeight: 600, color: "#94a3b8", textTransform: "uppercase" }}>FIRST SEEN</span>
                  <span style={{ fontSize: "12px", fontWeight: 500, color: "#1e293b" }}>-</span>
                </div>
              </div>

              <div style={{ marginBottom: "14px" }}>
                <span style={{ fontSize: "10px", fontWeight: 600, color: "#94a3b8", textTransform: "uppercase", display: "block", marginBottom: "2px" }}>OCCURRENCES</span>
                <span style={{ fontSize: "12px", fontWeight: 500, color: "#1e293b" }}>-</span>
              </div>

              {/* Inbound Email Box */}
              <div
                style={{
                  border: "1px solid #e2e8f0",
                  borderRadius: "4px",
                  overflow: "hidden",
                  marginBottom: "10px",
                }}
              >
                <div
                  style={{
                    backgroundColor: "#f1f5f9",
                    padding: "7px 12px",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    fontSize: "11px",
                    color: "#475569",
                    fontWeight: 500,
                  }}
                >
                  <span>Inbound email · THR-81779</span>
                  {/* <span style={{ fontFamily: "monospace", color: "#64748b" }}>raw-message.eml</span> */}
                </div>
                <div style={{ padding: "12px 14px", backgroundColor: "#ffffff" }}>
                  <div
                    style={{
                      border: "1px solid #fecaca",
                      backgroundColor: "rgb(229 231 206)",
                      color: "rgb(27 76 153)",
                      padding: "8px 12px",
                      borderRadius: "4px",
                      fontWeight: 600,
                      fontSize: "12px",
                      display: "flex",
                      alignItems: "center",
                      gap: "8px",
                      marginBottom: "12px",
                    }}
                  >
                    <span
                      style={{
                        width: "16px",
                        height: "16px",
                        borderRadius: "50%",
                        backgroundColor: "rgb(68 109 239)",
                        color: "#ffffff",
                        display: "inline-flex",
                        alignItems: "center",
                        justifyContent: "center",
                        fontSize: "11px",
                        fontWeight: "bold",
                        flexShrink: 0,
                      }}
                    >
                      !
                    </span>
                    <span>{selectedTicket.createdname || selectedTicket.remarks || "Yugandhar Kukka"}</span>
                  </div>

                  <div style={{ display: "grid", gridTemplateColumns: "110px 1fr", gap: "6px 14px", fontSize: "11.5px", fontFamily: "monospace, sans-serif" }}>
                    <span style={{ color: "#64748b" }}>From</span>
                    <span style={{ color: "#1e293b", fontWeight: 500 }}>customer contact</span>

                    <span style={{ color: "#64748b" }}>Module</span>
                    <span style={{ color: "#1e293b", fontWeight: 500 }}>{selectedTicket.module || "SAP SAC"}</span>

                    <span style={{ color: "#64748b" }}>Priority</span>
                    <span style={{ color: "#1e293b", fontWeight: 500 }}>{selectedPriorityCode} · triage</span>

                    <span style={{ color: "#64748b" }}>Confidence</span>
                    <span style={{ color: "#1e293b", fontWeight: 500 }}>0.84</span>
                  </div>
                </div>
              </div>

              <p style={{ fontSize: "11px", color: "#64748b", margin: "8px 0 14px" }}>
                No screenshot was attached to this request. The raw message is stored immutably and is the evidence of record until the consultant captures more.
              </p>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "1.2fr 1fr",
                  gap: "16px",
                  paddingTop: "14px",
                  borderTop: "1px solid #f1f5f9",
                }}
              >
                <div>
                  <span style={{ fontSize: "10px", fontWeight: 600, color: "#94a3b8", textTransform: "uppercase", display: "block", marginBottom: "8px" }}>
                    STEPS TO REPRODUCE
                  </span>
                  <div style={{ display: "flex", flexDirection: "column", gap: "6px", fontSize: "11.5px", color: "#334155" }}>
                    <div style={{ display: "flex", gap: "6px" }}>
                      <span style={{ color: "#0284c7", fontWeight: 600 }}>01</span>
                      <span>Reproduce the reported behaviour in the customer environment.</span>
                    </div>
                    <div style={{ display: "flex", gap: "6px" }}>
                      <span style={{ color: "#0284c7", fontWeight: 600 }}>02</span>
                      <span>Capture the message text and the system log entry as evidence.</span>
                    </div>
                    <div style={{ display: "flex", gap: "6px" }}>
                      <span style={{ color: "#0284c7", fontWeight: 600 }}>03</span>
                      <span>Confirm scope: users, transactions and business process affected.</span>
                    </div>
                  </div>
                </div>

                <div>
                  <span style={{ fontSize: "10px", fontWeight: 600, color: "#94a3b8", textTransform: "uppercase", display: "block", marginBottom: "8px" }}>
                    ATTACHMENTS AND IMPACT
                  </span>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "11.5px", fontWeight: 500, color: "#1e293b", marginBottom: "6px" }}>
                    {/* <span style={{ fontFamily: "monospace" }}>raw-message.eml</span> */}
                    <span style={{ color: "#94a3b8" }}>—</span>
                  </div>
                  <p style={{ fontSize: "11px", color: "#64748b", margin: 0, lineHeight: 1.45 }}>
                    Impact not yet quantified — confirm it with the customer during first response, before the priority is fixed.
                  </p>
                </div>
              </div>
            </div>

            {/* Card 4: Conversation */}
            <div className="mlp-td-card">
              <h3 className="mlp-td-card-title">Conversation (1 message)</h3>
              <div className="mlp-td-convo-list">
                <div className="mlp-td-convo-item customer">
                  <div className="mlp-td-convo-meta">
                    {selectedTicket.createdname || "-"} · {selectedTicket.createddate} · CustomerInboundEmail
                  </div>
                  <div className="mlp-td-convo-body">
                    {selectedTicket.createdname || "-"}, Reported by the customer through the support mailbox: 0 messages on this thread.
                  </div>
                </div>

                <div className="mlp-td-convo-item agent">
                  <div className="mlp-td-convo-meta">Triage & Assignment agent TicketEmailReceived</div>
                  <div className="mlp-td-convo-body">
                    Structured fields extracted and acknowledgement sent with reference {selectedTicket.ticketNo || "-"}.
                  </div>
                </div>
              </div>
            </div>

            {/* Card 5: Ticket actions — deterministic */}
            {/* <div className="mlp-td-card">
              <h3 className="mlp-td-card-title" style={{ marginBottom: 10 }}>
                Ticket actions — deterministic, written through the Ticket API
              </h3>
              <div className="mlp-td-actions-row">
                <button type="button" className="mlp-td-action-btn active">Assign</button>
                <button type="button" className="mlp-td-action-btn">Change status</button>
                <button type="button" className="mlp-td-action-btn">Add work note</button>
                <button type="button" className="mlp-td-action-btn">Pause clock (customer)</button>
                <button type="button" className="mlp-td-action-btn">Downgrade priority</button>
              </div>
              <p style={{ fontSize: 10, color: "#94a3b8", margin: 0 }}>
              </p>
            </div> */}
                {/* Tier 0 auto · Tier 1 one-click approval · Tier 2 human only — you hold Tier 2 authority. */}

            {/* Card 6: Assign and update */}
            {showAssignUpdateCard && (
              <div className="mlp-td-card">
                <div className="mlp-td-card-header">
                  <h3 className="mlp-td-card-title">
                    Assign and update {selectedTicket.ticketNo || "-"}
                  </h3>
                  {/* <span className="mlp-td-pill-badge">human in the loop</span> */}
                </div>
                <p style={{ fontSize: 11, color: "#64748b", margin: "0 0 10px" }}>
                  Nothing is written until you confirm. NeoAI can propose an owner and the next status; the decision and the record stay with you.
                </p>

                <div className="mlp-td-form-grid">
                  {/* ASSIGN TO */}
                  <div className="mlp-td-form-field">
                    <label className="mlp-td-form-label">
                      ASSIGN TO <span>*</span>
                    </label>
                    <FormControl size="small" fullWidth>
                      <Select
                        value={assignTo || ""}
                        onChange={(e) => setAssignTo(e.target.value)}
                        displayEmpty
                        sx={muiSelectEnabledSx}
                        MenuProps={menuProps}
                      >
                        <MenuItem value="" disabled sx={{ color: "#94a3b8", fontStyle: "italic" }}>
                          Select consultant
                        </MenuItem>
                        {assignTo &&
                          !employees.some(
                            (emp) =>
                              (emp.name || emp.employeeName || "").trim().toLowerCase() ===
                              assignTo.trim().toLowerCase()
                          ) && (
                            <MenuItem value={assignTo} title={assignTo}>
                              {assignTo}
                            </MenuItem>
                          )}
                        {employees.map((emp) => {
                          const empName = emp.name || emp.employeeName || "";
                          return (
                            <MenuItem key={emp.id || emp.employeeId || empName} value={empName} title={empName}>
                              {empName}
                            </MenuItem>
                          );
                        })}
                      </Select>
                    </FormControl>
                  </div>

                  {/* STATUS */}
                  <div className="mlp-td-form-field">
                    <label className="mlp-td-form-label">
                      STATUS <span>*</span>
                    </label>
                    <FormControl size="small" fullWidth>
                      <Select
                        value={assignStatus || ""}
                        onChange={(e) => setAssignStatus(e.target.value)}
                        displayEmpty
                        sx={muiSelectEnabledSx}
                        MenuProps={menuProps}
                      >
                        <MenuItem value="" disabled sx={{ color: "#94a3b8", fontStyle: "italic" }}>
                          Select status
                        </MenuItem>
                        <MenuItem value="Assigned" title="Assigned">
                          Assigned
                        </MenuItem>
                      </Select>
                    </FormControl>
                  </div>

                  {/* Type of Request */}
                  <div className="mlp-td-form-field">
                    <label className="mlp-td-form-label">
                      Type of Request <span>*</span>
                    </label>
                    <FormControl size="small" fullWidth>
                      <Select
                        value={assignTypeOfTicket || ""}
                        onChange={(e) => handleTypeOfRequestChange(e.target.value)}
                        displayEmpty
                        sx={muiSelectEnabledSx}
                        MenuProps={menuProps}
                      >
                        <MenuItem value="" disabled sx={{ color: "#94a3b8", fontStyle: "italic" }}>
                          Select Type of Request
                        </MenuItem>
                        <MenuItem value="Change Request" title="Change Request">
                          Change Request
                        </MenuItem>
                        <MenuItem value="Incident" title="Incident">
                          Incident
                        </MenuItem>
                        <MenuItem value="Service Request" title="Service Request">
                          Service Request
                        </MenuItem>
                      </Select>
                    </FormControl>
                  </div>

                  {/* PRIORITY */}
                  <div className="mlp-td-form-field">
                    <label className="mlp-td-form-label">
                      PRIORITY <span>*</span>
                    </label>
                    <FormControl size="small" fullWidth>
                      <Select
                        value={assignPriority || ""}
                        onChange={(e) => setAssignPriority(e.target.value)}
                        displayEmpty
                        sx={muiSelectEnabledSx}
                        MenuProps={menuProps}
                      >
                        <MenuItem value="" disabled sx={{ color: "#94a3b8", fontStyle: "italic" }}>
                          Select priority
                        </MenuItem>
                        {assignPriority &&
                          !availablePriorities.some(
                            (p) =>
                              (p.name || "").trim().toLowerCase() ===
                              assignPriority.trim().toLowerCase()
                          ) &&
                          (
                            (assignTypeOfTicket || "").toLowerCase().includes("change")
                              ? formatPriorityCode(assignPriority).toUpperCase() === "P4"
                              : (assignTypeOfTicket || "").toLowerCase().includes("incident")
                              ? ["P1", "P2", "P3"].includes(formatPriorityCode(assignPriority).toUpperCase())
                              : (assignTypeOfTicket || "").toLowerCase().includes("service")
                              ? ["P2", "P3", "P4"].includes(formatPriorityCode(assignPriority).toUpperCase())
                              : true
                          ) && (
                            <MenuItem value={assignPriority} title={assignPriority}>
                              {assignPriority}
                            </MenuItem>
                          )}
                        {availablePriorities.map((p) => {
                          const pCode = p.code || formatPriorityCode(p.name);
                          const pLabel = `${pCode} · ${p.name}`;
                          return (
                            <MenuItem key={p.id || p.code || p.name} value={p.name} title={pLabel}>
                              {pLabel}
                            </MenuItem>
                          );
                        })}
                      </Select>
                    </FormControl>
                  </div>

                  
                </div>

                {/* Work Note */}
                <div className="mlp-td-form-field">
                  <label className="mlp-td-form-label">Work note (optional)</label>
                  <textarea
                    className="mlp-td-textarea"
                    placeholder="Add work note..."
                    value={workNote}
                    onChange={(e) => setWorkNote(e.target.value)}
                  />
                </div>

                <div className="mlp-td-form-btns">
                  <button
                    type="button"
                    className="mlp-td-btn-submit"
                    onClick={handleReviewChangeClick}
                  >
                    Review change
                  </button>
                  <button
                    type="button"
                    className="mlp-td-btn-recommend"
                    onClick={handleFeatureNotImplemented}
                  >
                    Ask NeoAI to recommend
                  </button>
                  {/* <button type="button" className="mlp-td-link-btn">
                    See ranked candidates
                  </button> */}
                  {/* <span className="mlp-td-sub-muted">
                    {pendingCount > 0 ? `${pendingCount} pending changes` : "2 pending changes"}
                  </span> */}
                </div>

                {/* Alert Message right below Review change button */}
                {alertOpen && (
                  <div style={{ marginTop: 12, marginBottom: 12, animation: "fadeInUp 0.25s ease-out" }}>
                    <Alert
                      severity={alertType}
                      onClose={handleAlertClose}
                      sx={{
                        borderRadius: "8px",
                        fontSize: "12.5px",
                        fontWeight: 500,
                        boxShadow: "0 2px 8px rgba(0, 0, 0, 0.06)",
                      }}
                    >
                      {alertMessage}
                    </Alert>
                  </div>
                )}

                {/* Review change confirmation box */}
                {showReviewBox && (
                  <div className="mlp-td-review-box">
                    <h4 className="mlp-td-review-title">
                      Assigned {selectedTicket.ticketNo || "AAB2608266"} to consultant
                    </h4>
                    <div className="mlp-td-review-table">
                      <div className="mlp-td-review-row">
                        <span className="mlp-td-review-label">Owner</span>
                        <span className="mlp-td-review-val">
                          {assignTo || selectedTicket.name || "Abhineet Anand"}
                        </span>
                      </div>
                      <div className="mlp-td-review-row">
                        <span className="mlp-td-review-label">Status</span>
                        <span className="mlp-td-review-val">
                          {assignStatus || selectedTicket.ticketStatus || "Inprocess"}
                        </span>
                      </div>
                      {assignPriority && (
                        <div className="mlp-td-review-row">
                          <span className="mlp-td-review-label">Priority</span>
                          <span className="mlp-td-review-val">
                            {toPriorityPayloadString(assignPriority)}
                          </span>
                        </div>
                      )}
                      {assignTypeOfTicket && (
                        <div className="mlp-td-review-row">
                          <span className="mlp-td-review-label">Type of Request</span>
                          <span className="mlp-td-review-val">
                            {assignTypeOfTicket}
                          </span>
                        </div>
                      )}
                      {workNote && (
                        <div className="mlp-td-review-row">
                          <span className="mlp-td-review-label">Description</span>
                          <span className="mlp-td-review-val">
                            {workNote}
                          </span>
                        </div>
                      )}
                    </div>
                    <div className="mlp-td-review-actions">
                      <button
                        type="button"
                        className="mlp-td-btn-submit"
                        disabled={isSubmitting}
                        onClick={handleConfirmAndWrite}
                      >
                        {isSubmitting ? "Writing changes..." : "Confirm and send"}
                      </button>
                      <button
                        type="button"
                        className="mlp-td-review-cancel"
                        disabled={isSubmitting}
                        onClick={() => setShowReviewBox(false)}
                      >
                        Cancel
                      </button>
                    </div>

                    {isSubmitting && (
                      <div style={{ width: "100%", marginTop: "10px", borderRadius: "4px", overflow: "hidden" }}>
                        <LinearProgress sx={{ height: 4, borderRadius: 2 }} />
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* ── RIGHT COLUMN: AI ASSIST CARDS STACK (Shown when AI Help Panel is ON) ── */}
          {aiPanelOn && (
            <div className="mlp-td-right-col">
              {/* Card 1: AI Assist */}
              <div className="mlp-ai-card">
                <div className="mlp-ai-header">
                  <h4 className="mlp-ai-title">AI Assist</h4>
                  <span className="mlp-ai-badge">advisory only</span>
                </div>
                <p className="mlp-ai-desc">
                  Recommendations are advisory. Every output carries a confidence score and the evidence behind it — data policy is enforced by the platform, not by you.
                </p>
              </div>

              {/* Card 2: AI Summary */}
              <div className="mlp-ai-card">
                <div className="mlp-ai-header">
                  <h4 className="mlp-ai-title">AI Summary</h4>
                  <span className="mlp-ai-badge">AI RECOMMENDATION</span>
                </div>
                <p className="mlp-ai-desc">
                  Condense the description, email thread and approved attachments into a reviewable summary.
                </p>
                <button
                  type="button"
                  className="mlp-ai-btn"
                  onClick={handleFeatureNotImplemented}
                >
                  Generate AI Summary
                </button>
              </div>

              {/* Card 3: Category & Assignment */}
              <div className="mlp-ai-card">
                <div className="mlp-ai-header">
                  <h4 className="mlp-ai-title">Category & Assignment</h4>
                  <span className="mlp-ai-badge">TRIAGE</span>
                </div>
                <p className="mlp-ai-desc">
                  Recommend category, priority, sentiment and resolver team with a confidence score.
                </p>
                <button
                  type="button"
                  className="mlp-ai-btn"
                  onClick={handleFeatureNotImplemented}
                >
                  Suggest Category & Assignment
                </button>
              </div>

              {/* Card 4: Similar Tickets */}
              <div className="mlp-ai-card">
                <div className="mlp-ai-header">
                  <h4 className="mlp-ai-title">Similar Tickets</h4>
                  <span className="mlp-ai-badge">FAISS + BM25</span>
                </div>
                <p className="mlp-ai-desc">
                  Retrieve authorised historical tickets and approved knowledge articles.
                </p>
                <button
                  type="button"
                  className="mlp-ai-btn"
                  onClick={handleFeatureNotImplemented}
                >
                  Find Similar Tickets
                </button>
              </div>

              {/* Card 5: Draft Customer Response */}
              <div className="mlp-ai-card">
                <div className="mlp-ai-header">
                  <h4 className="mlp-ai-title">Draft Customer Response</h4>
                  <span className="mlp-ai-badge">HUMAN SEND ONLY</span>
                </div>
                <p className="mlp-ai-desc">
                  Prepare a response for the consultant to review. Never sent automatically.
                </p>
                <button
                  type="button"
                  className="mlp-ai-btn"
                  onClick={handleFeatureNotImplemented}
                >
                  Draft Customer Response
                </button>
              </div>
            </div>
          )}

          {/* ── BOTTOM AI ASSIST SECTION (Shown below all ticket cards when AI Help Panel is toggled OFF) ── */}
          {!aiPanelOn && (
            <div className="mlp-td-ai-bottom-section">
              <div className="mlp-td-ai-bottom-header">
                <div className="mlp-td-ai-bottom-header-left">
                  <h4 className="mlp-td-ai-bottom-title">AI Assist</h4>
                  <p className="mlp-td-ai-bottom-subtitle">
                    Recommendations are advisory. Every output carries a confidence score and the evidence behind it — data policy is enforced by the platform, not by you.
                  </p>
                </div>
                <span className="mlp-td-ai-bottom-badge">advisory only</span>
              </div>

              <div className="mlp-td-ai-bottom-grid">
                {/* Card 1: AI Summary */}
                <div className="mlp-ai-card">
                  <div className="mlp-ai-header">
                    <h4 className="mlp-ai-title">AI Summary</h4>
                    <span className="mlp-ai-badge">AI RECOMMENDATION</span>
                  </div>
                  <p className="mlp-ai-desc">
                    Condense the description, email thread and approved attachments into a reviewable summary.
                  </p>
                  <button
                    type="button"
                    className="mlp-ai-btn"
                    onClick={handleFeatureNotImplemented}
                  >
                    Generate AI Summary
                  </button>
                </div>

                {/* Card 2: Category & Assignment */}
                <div className="mlp-ai-card">
                  <div className="mlp-ai-header">
                    <h4 className="mlp-ai-title">Category & Assignment</h4>
                    <span className="mlp-ai-badge">TRIAGE</span>
                  </div>
                  <p className="mlp-ai-desc">
                    Recommend category, priority, sentiment and resolver team with a confidence score.
                  </p>
                  <button
                    type="button"
                    className="mlp-ai-btn"
                    onClick={handleFeatureNotImplemented}
                  >
                    Suggest Category & Assignment
                  </button>
                </div>

                {/* Card 3: Similar Tickets */}
                <div className="mlp-ai-card">
                  <div className="mlp-ai-header">
                    <h4 className="mlp-ai-title">Similar Tickets</h4>
                    <span className="mlp-ai-badge">FAISS + BM25</span>
                  </div>
                  <p className="mlp-ai-desc">
                    Retrieve authorised historical tickets and approved knowledge articles.
                  </p>
                  <button
                    type="button"
                    className="mlp-ai-btn"
                    onClick={handleFeatureNotImplemented}
                  >
                    Find Similar Tickets
                  </button>
                </div>

                {/* Card 4: Draft Customer Response */}
                <div className="mlp-ai-card">
                  <div className="mlp-ai-header">
                    <h4 className="mlp-ai-title">Draft Customer Response</h4>
                    <span className="mlp-ai-badge">OUTBOUND DRAFT</span>
                  </div>
                  <p className="mlp-ai-desc">
                    Prepare a response for the consultant to review. Never sent automatically.
                  </p>
                  <button
                    type="button"
                    className="mlp-ai-btn"
                    onClick={handleFeatureNotImplemented}
                  >
                    Draft Customer Response
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Empty state */
        <div className="mlp-placeholder-card" style={{ marginTop: 20 }}>
          <p style={{ color: "#64748b", margin: 0 }}>
            {searchText ? `No tickets match "${searchText}".` : "No tickets available."}
          </p>
        </div>
      )}

      {/* Screenshot Preview Modal */}
      <Dialog
        open={previewModalOpen}
        onClose={() => setPreviewModalOpen(false)}
        maxWidth="md"
        fullWidth
        PaperProps={{
          style: {
            borderRadius: 8,
            overflow: "hidden",
            maxHeight: "90vh",
          },
        }}
      >
        <DialogTitle
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            padding: "12px 20px",
            backgroundColor: "#0f172a",
            color: "#ffffff",
            fontSize: "14px",
            fontWeight: 600,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "8px", overflow: "hidden" }}>
            <span>{screenshotData?.fileName || `Ticket_${selectedTicket?.ticketNo || ""}.png`}</span>
            {selectedTicket?.ticketNo && (
              <span
                style={{
                  fontSize: "11px",
                  padding: "2px 8px",
                  borderRadius: "4px",
                  backgroundColor: "#334155",
                  color: "#cbd5e1",
                  fontWeight: 500,
                }}
              >
                {selectedTicket.ticketNo}
              </span>
            )}
          </div>
          <IconButton
            onClick={() => setPreviewModalOpen(false)}
            size="small"
            style={{ color: "#cbd5e1" }}
          >
            <CloseIcon fontSize="small" />
          </IconButton>
        </DialogTitle>
        <DialogContent
          style={{
            padding: "20px",
            backgroundColor: "#f8fafc",
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            minHeight: "350px",
            overflow: "auto",
          }}
        >
          {screenshotData?.screenshot ? (
            <img
              src={getScreenshotDataUrl(screenshotData)}
              alt={screenshotData.fileName || "Ticket Screenshot"}
              style={{
                maxWidth: "100%",
                maxHeight: "70vh",
                objectFit: "contain",
                borderRadius: "6px",
                boxShadow: "0 4px 12px rgba(0,0,0,0.12)",
                backgroundColor: "#ffffff",
              }}
            />
          ) : (
            <p style={{ color: "#64748b" }}>No screenshot image available to preview.</p>
          )}
        </DialogContent>
        <DialogActions
          style={{
            padding: "10px 20px",
            backgroundColor: "#ffffff",
            borderTop: "1px solid #e2e8f0",
            display: "flex",
            justifyContent: "space-between",
          }}
        >
          <span style={{ fontSize: "12px", color: "#64748b" }}>
            {screenshotData?.contentType ? `Format: ${screenshotData.contentType}` : "Image"}
          </span>
          <div style={{ display: "flex", gap: "8px" }}>
            {screenshotData?.screenshot && (
              <Button
                variant="contained"
                size="small"
                onClick={handleDownloadScreenshot}
                startIcon={<DownloadOutlined />}
                style={{
                  backgroundColor: "#15803d",
                  textTransform: "none",
                  fontWeight: 600,
                  fontSize: "12px",
                }}
              >
                Download
              </Button>
            )}
            <Button
              variant="outlined"
              size="small"
              onClick={() => setPreviewModalOpen(false)}
              style={{
                color: "#475569",
                borderColor: "#cbd5e1",
                textTransform: "none",
                fontSize: "12px",
              }}
            >
              Close
            </Button>
          </div>
        </DialogActions>
      </Dialog>

      {/* Feature Not Implemented Toast Notification */}
      <Snackbar
        open={toastOpen}
        autoHideDuration={4000}
        onClose={() => setToastOpen(false)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
      >
        <Alert
          onClose={() => setToastOpen(false)}
          severity="info"
          sx={{
            borderRadius: "8px",
            fontSize: "12.5px",
            fontWeight: 500,
            boxShadow: "0 4px 12px rgba(0, 0, 0, 0.15)",
            backgroundColor: "#043329",
            color: "#ffffff",
            "& .MuiAlert-icon": {
              color: "#34d399",
            },
            "& .MuiAlert-action": {
              color: "#ffffff",
            },
          }}
        >
          {toastMessage}
        </Alert>
      </Snackbar>
    </>
  );
};

export default TicketDetailsPage;
