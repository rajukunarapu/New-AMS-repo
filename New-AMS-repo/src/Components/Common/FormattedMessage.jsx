import React, { useState, useContext, useRef, useEffect } from "react";
import ThemeContext from "../../Context/ThemeContext";

// Standard label definitions for AMS ticket properties
const STANDARD_LABELS = [
  { keys: ["ticketNo", "ticketId", "id", "number"], label: "Ticket Number / ID", isCode: true, isAccent: true },
  { keys: ["clientName", "client"], label: "Client Name", isCode: true },
  { keys: ["ticketStatus", "status", "ticketStaus"], label: "Ticket Status", isBadge: true, type: "status" },
  { keys: ["priority"], label: "Priority", isBadge: true, type: "priority" },
  { keys: ["typeofticket", "typeOfTicket", "typeofTicket", "type", "ticketType", "ticket_type", "category", "ticketCategory", "issueType"], label: "Type of Ticket", isCode: true },
  { keys: ["assigntogroup", "group"], label: "Assigned Group", isCode: true },
  { keys: ["module"], label: "Module", isCode: true },
  { keys: ["reportedby", "createdname"], label: "Reported By", isCode: false },
  { keys: ["createdEmails"], label: "Reporter Email", isCode: false },
  { keys: ["reportedon", "createddate"], label: "Reported Date", isCode: true, isDate: true },
  { keys: ["reportedontime"], label: "Reported Time", isCode: true },
  { keys: ["descriptionofTicket", "description", "problem"], label: "Description", isFullWidth: true },
  { keys: ["txnId"], label: "Transaction ID", isCode: true },
  { keys: ["ams"], label: "AMS System", isCode: true },
  { keys: ["assignee", "assignedTo", "assignedtoName", "consultantName", "assignedConsultant", "responsibleBy", "name", "technician"], label: "Assignee", isCode: false },
  { keys: ["remarks"], label: "Remarks / Notes", isFullWidth: true },
  { keys: ["resolution", "solution", "resolutionNotes", "resolutionDetails"], label: "Resolution", isFullWidth: true },
  { keys: ["rootCause", "root_cause", "statedRootCause", "rca"], label: "Root Cause", isFullWidth: true },
  { keys: ["closing_note", "closingRemarks"], label: "Closing Note", isFullWidth: true },
  { keys: ["outcome", "resolutionOutcome"], label: "Outcome", isCode: false },
  { keys: ["screenshort", "attachment"], label: "Screenshot / Attachment", isFullWidth: true },
];

/**
 * Image Thumbnail Component with Click-to-Expand Modal / Lightbox View
 */
export const ImageThumbnail = ({ src, alt = "Screenshot Preview" }) => {
  const [isExpanded, setIsExpanded] = useState(false);

  if (!src || typeof src !== "string" || !src.includes("data:image/")) {
    return <span>{src || "None"}</span>;
  }

  let dataUrl = src.trim();
  if (dataUrl.includes('src="')) {
    const match = dataUrl.match(/src=["'](data:image\/[^"']+)["']/i);
    if (match) dataUrl = match[1];
  }
  if (dataUrl.startsWith("`") && dataUrl.endsWith("`")) {
    dataUrl = dataUrl.slice(1, -1);
  }

  // Extract full data:image payload up to quote, space, or angle bracket
  const match = dataUrl.match(/data:image\/[^"'\s`<>]+/i);
  if (match) {
    dataUrl = match[0];
  }

  // Remove any custom ;name=... parameter from Data URL for valid W3C browser HTML <img src="..."> rendering
  dataUrl = dataUrl.replace(/;name=[^;]+;base64,/i, ";base64,");
  dataUrl = dataUrl.replace(/;name=[^;]+;/i, ";");

  // Remove internal whitespace/newlines from Base64 payload to ensure clean browser rendering
  if (dataUrl.includes(";base64,")) {
    const parts = dataUrl.split(";base64,");
    dataUrl = `${parts[0]};base64,${parts[1].replace(/\s+/g, "")}`;
  }


  return (
    <>
      <div style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-start", marginTop: "4px", gap: "4px" }}>
        <img
          src={dataUrl}
          alt={alt}
          onClick={() => setIsExpanded(true)}
          title="Click to view full size"
          style={{
            maxWidth: "160px",
            maxHeight: "120px",
            borderRadius: "6px",
            border: "1px solid rgba(148, 163, 184, 0.4)",
            cursor: "pointer",
            objectFit: "contain",
            boxShadow: "0 2px 8px rgba(0, 0, 0, 0.15)",
            backgroundColor: "#000",
            transition: "transform 0.15s ease",
          }}
        />
        <span
          onClick={() => setIsExpanded(true)}
          style={{
            fontSize: "10px",
            color: "#3b82f6",
            cursor: "pointer",
            fontWeight: 600,
            textDecoration: "underline",
          }}
        >
          View full size
        </span>
      </div>

      {isExpanded && (
        <div
          onClick={() => setIsExpanded(false)}
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            width: "100vw",
            height: "100vh",
            backgroundColor: "rgba(0, 0, 0, 0.85)",
            zIndex: 999999,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            backdropFilter: "blur(6px)",
            padding: "20px",
            boxSizing: "border-box",
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              position: "relative",
              maxWidth: "92vw",
              maxHeight: "92vh",
              background: "#1e293b",
              borderRadius: "12px",
              padding: "16px",
              boxShadow: "0 20px 40px rgba(0,0,0,0.6)",
              border: "1px solid rgba(255,255,255,0.1)",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
            }}
          >
            <div style={{ width: "100%", display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px", borderBottom: "1px solid #334155", paddingBottom: "8px" }}>
              <span style={{ color: "#ffffff", fontSize: "13px", fontWeight: 700 }}>
                📷 Screenshot Preview
              </span>
              <button
                type="button"
                onClick={() => setIsExpanded(false)}
                style={{
                  background: "#ef4444",
                  color: "#ffffff",
                  border: "none",
                  borderRadius: "50%",
                  width: "28px",
                  height: "28px",
                  fontSize: "14px",
                  fontWeight: "bold",
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                ✕
              </button>
            </div>
            <img
              src={dataUrl}
              alt={alt}
              style={{
                maxWidth: "88vw",
                maxHeight: "80vh",
                borderRadius: "8px",
                objectFit: "contain",
              }}
            />
          </div>
        </div>
      )}
    </>
  );
};

/**
 * Helper to determine current theme (Dark or Light)
 */
const useIsDark = () => {
  const themeCtx = useContext(ThemeContext);
  if (themeCtx && typeof themeCtx.isDark === "boolean") {
    return themeCtx.isDark;
  }
  if (typeof document !== "undefined") {
    return document.body.classList.contains("dark-theme") || document.documentElement.getAttribute("data-theme") === "dark";
  }
  return false;
};

/**
 * Helper to get value for a label definition from a ticket dictionary
 */
const getFieldValue = (ticket, keys) => {
  for (const k of keys) {
    if (ticket && ticket[k] !== undefined && ticket[k] !== null && String(ticket[k]).trim() !== "") {
      return ticket[k];
    }
  }
  return null;
};

/**
 * Priority Badge styling helper
 */
const renderPriorityBadge = (val, isDark) => {
  const v = String(val || "").toLowerCase();
  const textColor = isDark ? "#ffffff" : "#000000";

  if (v.includes("missing") || v.includes("required") || v.includes("not provided")) {
    return (
      <span
        style={{
          padding: "2px 8px",
          borderRadius: "12px",
          fontSize: "11px",
          fontWeight: 700,
          backgroundColor: isDark ? "rgba(239, 68, 68, 0.2)" : "#fef2f2",
          color: isDark ? "#f87171" : "#dc2626",
          border: `1px solid ${isDark ? "#ef4444" : "#fca5a5"}`,
          display: "inline-block",
        }}
      >
        {val}
      </span>
    );
  }

  let bg = isDark ? "#450a0a" : "#fef2f2";
  let border = isDark ? "#991b1b" : "#fca5a5";

  if (v.includes("very high") || v.includes("critical") || v.includes("p1")) {
    bg = isDark ? "rgba(239, 68, 68, 0.2)" : "#fef2f2";
    border = isDark ? "#ef4444" : "#fca5a5";
  } else if (v.includes("high") || v.includes("p2")) {
    bg = isDark ? "rgba(249, 115, 22, 0.2)" : "#fff7ed";
    border = isDark ? "#f97316" : "#fdba74";
  } else if (v.includes("medium") || v.includes("p3")) {
    bg = isDark ? "rgba(234, 179, 8, 0.2)" : "#fefce8";
    border = isDark ? "#eab308" : "#fde047";
  } else {
    bg = isDark ? "rgba(14, 165, 233, 0.2)" : "#f0f9ff";
    border = isDark ? "#0ea5e9" : "#7dd3fc";
  }

  return (
    <span
      style={{
        padding: "2px 8px",
        borderRadius: "12px",
        fontSize: "11px",
        fontWeight: 700,
        backgroundColor: bg,
        color: textColor,
        border: `1px solid ${border}`,
        display: "inline-block",
      }}
    >
      {val}
    </span>
  );
};

/**
 * Status Badge styling helper
 */
const renderStatusBadge = (val, isDark) => {
  const v = String(val || "").toLowerCase();
  const textColor = isDark ? "#ffffff" : "#000000";

  if (v.includes("missing") || v.includes("required")) {
    return (
      <span
        style={{
          padding: "2px 8px",
          borderRadius: "12px",
          fontSize: "11px",
          fontWeight: 700,
          backgroundColor: isDark ? "rgba(239, 68, 68, 0.2)" : "#fef2f2",
          color: isDark ? "#f87171" : "#dc2626",
          border: `1px solid ${isDark ? "#ef4444" : "#fca5a5"}`,
          display: "inline-block",
        }}
      >
        {val}
      </span>
    );
  }

  let bg = isDark ? "rgba(34, 197, 94, 0.2)" : "#f0fdf4";
  let border = isDark ? "#22c55e" : "#86efac";

  if (v.includes("closed") || v.includes("resolved") || v.includes("completed")) {
    bg = isDark ? "rgba(148, 163, 184, 0.2)" : "#f3f4f6";
    border = isDark ? "#64748b" : "#d1d5db";
  } else if (v.includes("progress") || v.includes("working") || v.includes("allocation")) {
    bg = isDark ? "rgba(59, 130, 246, 0.2)" : "#eff6ff";
    border = isDark ? "#3b82f6" : "#93c5fd";
  } else if (v.includes("triage") || v.includes("pending")) {
    bg = isDark ? "rgba(249, 115, 22, 0.2)" : "#fff7ed";
    border = isDark ? "#f97316" : "#fdba74";
  }

  return (
    <span
      style={{
        padding: "2px 8px",
        borderRadius: "12px",
        fontSize: "11px",
        fontWeight: 700,
        backgroundColor: bg,
        color: textColor,
        border: `1px solid ${border}`,
        display: "inline-block",
      }}
    >
      {val}
    </span>
  );
};

/**
 * Render a single Ticket Card showing ALL extracted labels
 */
export const SingleTicketCard = ({ ticket, title = null }) => {
  const isDark = useIsDark();
  if (!ticket || typeof ticket !== "object") return null;

  const textColor = isDark ? "#f8fafc" : "#0f172a";
  const mutedColor = isDark ? "#94a3b8" : "#64748b";
  const cardBg = isDark ? "#0f172a" : "#ffffff";
  const cardBorder = isDark ? "#334155" : "#e2e8f0";
  const subtleBg = isDark ? "#1e293b" : "#f8fafc";
  const codeBg = isDark ? "rgba(255, 255, 255, 0.06)" : "#f8fafc";
  const codeBorder = isDark ? "#334155" : "#e2e8f0";
  const accentColor = isDark ? "#34d399" : "#047857";

  const formatDateOnly = (raw) => {
    const datePart = String(raw || "").split("T")[0].trim();
    if (!datePart) return String(raw || "");
    const parsed = new Date(`${datePart}T00:00:00`);
    if (Number.isNaN(parsed.getTime())) return String(raw);
    return parsed.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
  };

  const ticketIdVal = getFieldValue(ticket, ["ticketNo", "ticketId", "txnId", "id"]) || "Ticket Details";
  const ticketStatusVal = getFieldValue(ticket, ["ticketStatus", "status", "ticketStaus"]);
  const txnIdVal = getFieldValue(ticket, ["txnId"]);
  const amsVal = getFieldValue(ticket, ["ams"]);
  const assignedGroupVal = getFieldValue(ticket, ["assigntogroup", "group"]);
  const remarksVal = getFieldValue(ticket, ["remarks"]);
  const reportedDateVal = getFieldValue(ticket, ["reportedon", "createddate"]);
  const reportedTimeVal = getFieldValue(ticket, ["reportedontime"]);

  const processedKeys = new Set([
    "ticketNo", "ticketId", "id", "number",
    "ticketStatus", "status", "ticketStaus",
    "txnId", "ams",
    "reportedon", "createddate", "reportedontime",
  ]);

  const topSections = [];
  const gridItems = [];
  const bottomSections = [];

  // Description goes cleanly right under the header
  const descDef = STANDARD_LABELS.find((d) => d.label === "Description");
  const descVal = descDef ? getFieldValue(ticket, descDef.keys) : null;
  if (descVal !== null) {
    topSections.push({ label: "Description", value: descVal });
    descDef.keys.forEach((k) => processedKeys.add(k));
  }

  // Ordered compact grid labels (excluding header/combined/full-width fields)
  const gridLabelsOrder = [
    "Client Name",
    "Priority",
    "Type of Ticket",
    "Assigned Group",
    "Module",
    "Assignee",
    "Reported By",
    "Reporter Email",
    "Outcome",
  ];

  gridLabelsOrder.forEach((targetLabel) => {
    const def = STANDARD_LABELS.find((d) => d.label === targetLabel);
    if (!def) return;
    const val = getFieldValue(ticket, def.keys);
    def.keys.forEach((k) => processedKeys.add(k));
    if (val === null) return;
    if (
      targetLabel === "Module" &&
      assignedGroupVal &&
      String(val).trim().toLowerCase() === String(assignedGroupVal).trim().toLowerCase()
    ) {
      return;
    }
    gridItems.push({
      label: def.label,
      value: val,
      isBadge: def.isBadge,
      type: def.type,
      isCode: def.isCode,
    });
  });

  if (reportedDateVal || (reportedTimeVal && reportedTimeVal !== "00:00:00")) {
    const formattedDate = reportedDateVal ? formatDateOnly(reportedDateVal) : "";
    const timePart = reportedTimeVal && reportedTimeVal !== "00:00:00" ? String(reportedTimeVal).trim() : "";
    const combined = [formattedDate, timePart].filter(Boolean).join(", ");
    if (combined) {
      gridItems.push({
        label: "Reported On",
        value: combined,
        isCode: true,
      });
    }
  }

  // Full-width bottom evidence sections
  ["Remarks / Notes", "Resolution", "Root Cause", "Closing Note", "Screenshot / Attachment"].forEach((targetLabel) => {
    const def = STANDARD_LABELS.find((d) => d.label === targetLabel);
    if (!def) return;
    const val = getFieldValue(ticket, def.keys);
    def.keys.forEach((k) => processedKeys.add(k));
    if (val === null) return;
    if (targetLabel === "Resolution" && remarksVal && String(val).trim() === String(remarksVal).trim()) {
      return;
    }
    bottomSections.push({ label: def.label, value: val });
  });

  const hasAssignee = Boolean(
    getFieldValue(ticket, ["assignee", "assignedTo", "assignedtoName", "consultantName", "assignedConsultant", "responsibleBy", "name", "technician"])
  );

  Object.keys(ticket).forEach((k) => {
    if (k === "assignment_note" && hasAssignee) return;
    if (!processedKeys.has(k) && !k.startsWith("_") && ticket[k] !== null && ticket[k] !== undefined && String(ticket[k]).trim() !== "") {
      const humanLabel = k
        .replace(/_/g, " ")
        .replace(/([a-z])([A-Z])/g, "$1 $2")
        .replace(/\s+/g, " ")
        .trim()
        .replace(/^./, (str) => str.toUpperCase());
      const strVal = String(ticket[k]);
      if (strVal.length > 40 || strVal.includes("data:image/")) {
        bottomSections.push({ label: humanLabel, value: ticket[k] });
      } else {
        gridItems.push({ label: humanLabel, value: ticket[k], isBadge: false, isCode: false });
      }
    }
  });

  return (
    <div
      style={{
        marginTop: "10px",
        marginBottom: "10px",
        background: cardBg,
        border: `1px solid ${cardBorder}`,
        borderRadius: "14px",
        padding: "16px 20px",
        boxShadow: isDark ? "0 4px 14px rgba(0, 0, 0, 0.35)" : "0 2px 10px rgba(15, 23, 42, 0.05)",
        color: textColor,
      }}
    >
      {/* Card Header: Ticket ID + System/TXN chips + Status Badge */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "10px",
          marginBottom: "14px",
          paddingBottom: "12px",
          borderBottom: `1px solid ${cardBorder}`,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
          <span style={{ fontWeight: 700, fontSize: "15px", color: textColor }}>
            {title || (
              <>
                Ticket: <span style={{ color: accentColor }}>{ticketIdVal}</span>
              </>
            )}
          </span>
          {amsVal && (
            <span
              style={{
                fontSize: "11px",
                fontWeight: 600,
                color: mutedColor,
                background: subtleBg,
                border: `1px solid ${cardBorder}`,
                padding: "2px 8px",
                borderRadius: "999px",
              }}
            >
              {String(amsVal)}
            </span>
          )}
          {txnIdVal && String(txnIdVal) !== String(ticketIdVal) && (
            <span
              style={{
                fontSize: "11px",
                fontWeight: 600,
                color: mutedColor,
                background: subtleBg,
                border: `1px solid ${cardBorder}`,
                padding: "2px 8px",
                borderRadius: "999px",
              }}
            >
              TXN #{String(txnIdVal)}
            </span>
          )}
        </div>
        {ticketStatusVal && renderStatusBadge(ticketStatusVal, isDark)}
      </div>

      {/* Prominent Description */}
      {topSections.map((sec, idx) => (
        <div
          key={idx}
          style={{
            marginBottom: "14px",
            background: subtleBg,
            border: `1px solid ${cardBorder}`,
            borderRadius: "10px",
            padding: "10px 14px",
          }}
        >
          <div
            style={{
              fontSize: "10.5px",
              color: mutedColor,
              fontWeight: 700,
              letterSpacing: "0.05em",
              textTransform: "uppercase",
              marginBottom: "4px",
            }}
          >
            {sec.label}
          </div>
          <div style={{ fontSize: "13.5px", fontWeight: 600, color: textColor, lineHeight: "1.45", wordBreak: "break-word" }}>
            {String(sec.value)}
          </div>
        </div>
      ))}

      {/* Balanced 4-Column Metadata Grid */}
      {gridItems.length > 0 && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(195px, 1fr))",
            gap: "12px 18px",
            fontSize: "12.5px",
            color: textColor,
          }}
        >
          {gridItems.map((item, idx) => (
            <div
              key={idx}
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "flex-start",
                gap: "4px",
                minWidth: 0,
              }}
            >
              <div
                style={{
                  fontSize: "10.5px",
                  color: mutedColor,
                  fontWeight: 700,
                  letterSpacing: "0.05em",
                  textTransform: "uppercase",
                }}
              >
                {item.label}
              </div>
              <div style={{ color: textColor, fontWeight: 600, wordBreak: "break-word", lineHeight: "1.4", width: "100%" }}>
                {String(item.value).includes("data:image/") ? (
                  <ImageThumbnail src={String(item.value)} alt={item.label} />
                ) : item.isBadge ? (
                  item.type === "priority" ? (
                    renderPriorityBadge(item.value, isDark)
                  ) : (
                    renderStatusBadge(item.value, isDark)
                  )
                ) : item.isCode ? (
                  <code
                    style={{
                      display: "inline-block",
                      background: codeBg,
                      border: `1px solid ${codeBorder}`,
                      padding: "2px 8px",
                      borderRadius: "6px",
                      fontSize: "12px",
                      color: textColor,
                      fontWeight: 600,
                      maxWidth: "100%",
                      wordBreak: "break-word",
                    }}
                  >
                    {String(item.value)}
                  </code>
                ) : (
                  String(item.value)
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Full-Width Evidence / Remarks / Screenshot Sections */}
      {bottomSections.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "10px", marginTop: "14px" }}>
          {bottomSections.map((sec, idx) => (
            <div
              key={idx}
              style={{
                background: subtleBg,
                border: `1px solid ${cardBorder}`,
                borderRadius: "10px",
                padding: "10px 14px",
              }}
            >
              <div
                style={{
                  fontSize: "10.5px",
                  color: mutedColor,
                  fontWeight: 700,
                  letterSpacing: "0.05em",
                  textTransform: "uppercase",
                  marginBottom: "4px",
                }}
              >
                {sec.label}
              </div>
              <div style={{ fontSize: "12.5px", fontWeight: 600, color: textColor, wordBreak: "break-word", lineHeight: "1.45" }}>
                {String(sec.value).includes("data:image/") ? (
                  <ImageThumbnail src={String(sec.value)} alt={sec.label} />
                ) : (
                  String(sec.value)
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

const DEFAULT_COL_WIDTHS = {
  id: 112,
  client: 126,
  description: null,
  priority: 196,
  status: 196,
};
const DEFAULT_TABLE_HEIGHT = 252;
const DEFAULT_DETAIL_WIDTH = 290;

/**
 * Multi Ticket Table with adjustable columns, height, and split-pane master-detail view
 */
export const MultiTicketTable = ({ tickets }) => {
  const isDark = useIsDark();
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [filterText, setFilterText] = useState("");
  const [colWidths, setColWidths] = useState(DEFAULT_COL_WIDTHS);
  const [tableHeight, setTableHeight] = useState(DEFAULT_TABLE_HEIGHT);
  const [detailWidth, setDetailWidth] = useState(DEFAULT_DETAIL_WIDTH);
  const [isNarrow, setIsNarrow] = useState(false);
  const [activeResize, setActiveResize] = useState(null);

  const containerRef = useRef(null);
  const thRefs = useRef({});
  const dragCleanupRef = useRef(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const updateWidth = () => setIsNarrow(el.getBoundingClientRect().width < 640);
    updateWidth();
    const observer = new ResizeObserver(updateWidth);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!activeResize) return undefined;
    const cursor =
      activeResize === "height"
        ? "ns-resize"
        : activeResize === "detail"
          ? "ew-resize"
          : "col-resize";
    const prevCursor = document.body.style.cursor;
    const prevSelect = document.body.style.userSelect;
    document.body.style.cursor = cursor;
    document.body.style.userSelect = "none";
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevSelect;
    };
  }, [activeResize]);

  useEffect(() => {
    return () => {
      if (dragCleanupRef.current) dragCleanupRef.current();
    };
  }, []);

  if (!tickets || !Array.isArray(tickets) || tickets.length === 0) return null;

  const textColor = isDark ? "#f8fafc" : "#0f172a";
  const mutedColor = isDark ? "#94a3b8" : "#64748b";
  const tableBg = isDark ? "#0f172a" : "#ffffff";
  const headerBg = isDark ? "#1e293b" : "#f8fafc";
  const tableBorder = isDark ? "#334155" : "#e2e8f0";
  const rowBorder = isDark ? "#1e293b" : "#e2e8f0";
  const accentColor = isDark ? "#34d399" : "#047857";
  const selectedRowBg = isDark ? "rgba(16, 185, 129, 0.16)" : "#ecfdf5";
  const handleHoverColor = isDark ? "#34d399" : "#10b981";

  const startDrag = (onMove, kind) => {
    if (dragCleanupRef.current) dragCleanupRef.current();
    setActiveResize(kind);

    const handleMouseMove = (ev) => onMove(ev);
    const cleanup = () => {
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", cleanup);
      setActiveResize(null);
      dragCleanupRef.current = null;
    };

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", cleanup);
    dragCleanupRef.current = cleanup;
  };

  const handleColResizeStart = (colKey, minWidth, e) => {
    e.preventDefault();
    e.stopPropagation();
    const thEl = thRefs.current[colKey];
    const startWidth = thEl ? thEl.getBoundingClientRect().width : colWidths[colKey] || minWidth;
    const startX = e.clientX;

    startDrag(
      (ev) => {
        const nextWidth = Math.max(minWidth, Math.round(startWidth + (ev.clientX - startX)));
        setColWidths((prev) => ({ ...prev, [colKey]: nextWidth }));
      },
      `col-${colKey}`
    );
  };

  const handleHeightResizeStart = (e) => {
    e.preventDefault();
    const startY = e.clientY;
    const startHeight = tableHeight;
    startDrag(
      (ev) => {
        const nextHeight = Math.min(680, Math.max(140, Math.round(startHeight + (ev.clientY - startY))));
        setTableHeight(nextHeight);
      },
      "height"
    );
  };

  const handleDetailResizeStart = (e) => {
    e.preventDefault();
    const startX = e.clientX;
    const startWidth = detailWidth;
    const containerWidth = containerRef.current ? containerRef.current.getBoundingClientRect().width : 900;
    const maxDetail = Math.min(540, Math.max(260, Math.round(containerWidth * 0.55)));
    startDrag(
      (ev) => {
        const nextWidth = Math.min(maxDetail, Math.max(220, Math.round(startWidth + (startX - ev.clientX))));
        setDetailWidth(nextWidth);
      },
      "detail"
    );
  };

  const query = filterText.trim().toLowerCase();
  const filteredTickets = query
    ? tickets.filter((row) =>
      [
        getFieldValue(row, ["ticketNo", "ticketId", "txnId", "id"]),
        getFieldValue(row, ["clientName", "client"]),
        getFieldValue(row, ["typeofticket", "typeOfTicket", "type", "ticketType"]),
        getFieldValue(row, ["priority"]),
        getFieldValue(row, ["ticketStatus", "status"]),
        getFieldValue(row, ["assigntogroup", "group", "module"]),
        getFieldValue(row, ["descriptionofTicket", "description", "name"]),
      ]
        .filter(Boolean)
        .some((val) => String(val).toLowerCase().includes(query))
    )
    : tickets;

  const hasManyTickets = filteredTickets.length > 5;
  const isLayoutCustomized =
    colWidths.id !== DEFAULT_COL_WIDTHS.id ||
    colWidths.client !== DEFAULT_COL_WIDTHS.client ||
    colWidths.description !== DEFAULT_COL_WIDTHS.description ||
    colWidths.priority !== DEFAULT_COL_WIDTHS.priority ||
    colWidths.status !== DEFAULT_COL_WIDTHS.status ||
    (hasManyTickets && tableHeight !== DEFAULT_TABLE_HEIGHT) ||
    detailWidth !== DEFAULT_DETAIL_WIDTH;

  const resetLayout = () => {
    setColWidths(DEFAULT_COL_WIDTHS);
    setTableHeight(DEFAULT_TABLE_HEIGHT);
    setDetailWidth(DEFAULT_DETAIL_WIDTH);
  };

  const activeTicket =
    selectedIndex !== null && filteredTickets[selectedIndex]
      ? filteredTickets[selectedIndex]
      : null;

  const activeTicketId = activeTicket
    ? getFieldValue(activeTicket, ["ticketNo", "ticketId", "txnId", "id"]) || `T-${selectedIndex + 1}`
    : "";
  const activeDescription = activeTicket
    ? getFieldValue(activeTicket, ["descriptionofTicket", "description", "name"])
    : "";
  const activeRemarks = activeTicket
    ? getFieldValue(activeTicket, ["remarks", "resolution", "solution"])
    : "";
  const activeScreenshot = activeTicket
    ? getFieldValue(activeTicket, ["screenshort", "attachment"])
    : "";

  const formatReported = (row) => {
    const dt = getFieldValue(row, ["reportedon", "createddate"]);
    const tm = getFieldValue(row, ["reportedontime"]);
    if (!dt && !tm) return "—";
    const datePart = dt ? String(dt).split("T")[0] : "";
    let formattedDate = datePart;
    if (datePart) {
      const parsed = new Date(`${datePart}T00:00:00`);
      if (!Number.isNaN(parsed.getTime())) {
        formattedDate = parsed.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
      }
    }
    return tm && tm !== "00:00:00" ? `${formattedDate}${formattedDate ? ", " : ""}${tm}` : formattedDate || "—";
  };

  const minTableWidth =
    colWidths.id +
    colWidths.client +
    (colWidths.description !== null ? colWidths.description : 240) +
    colWidths.priority +
    colWidths.status;

  const columns = [
    { key: "id", label: "Ticket ID", width: colWidths.id, minWidth: 85 },
    { key: "client", label: "Client", width: colWidths.client, minWidth: 85 },
    { key: "description", label: "Description", width: null, minWidth: 160 },
    { key: "priority", label: "Priority", width: colWidths.priority, minWidth: 120 },
    { key: "status", label: "Status", width: colWidths.status, minWidth: 110 },
  ];

  const rowPresets = [
    { label: "5", height: 252 },
    { label: "10", height: 458 },
    { label: "15", height: 664 },
  ];

  return (
    <div
      ref={containerRef}
      style={{
        marginTop: "10px",
        background: tableBg,
        border: `1px solid ${tableBorder}`,
        borderRadius: "14px",
        overflow: "hidden",
        boxShadow: isDark ? "0 4px 12px rgba(0, 0, 0, 0.35)" : "0 2px 10px rgba(15, 23, 42, 0.05)",
        display: "flex",
        flexWrap: isNarrow ? "wrap" : "nowrap",
        alignItems: "stretch",
      }}
    >
      {/* Left Master Pane: Count + Filter + Adjustable Table */}
      <div style={{ flex: "1 1 0%", minWidth: 0, display: "flex", flexDirection: "column" }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "10px",
            padding: "10px 14px",
            background: tableBg,
            borderBottom: `1px solid ${tableBorder}`,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <span style={{ fontSize: "14px", fontWeight: 700, color: textColor }}>
              {filteredTickets.length} ticket{filteredTickets.length === 1 ? "" : "s"}
              {query ? ` of ${tickets.length}` : ""}
            </span>
            {filteredTickets.length > 5 && (
              <div
                aria-label="Visible rows preset"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "2px",
                  padding: "2px",
                  borderRadius: "7px",
                  background: headerBg,
                  border: `1px solid ${tableBorder}`,
                }}
              >
                <span style={{ fontSize: "10.5px", color: mutedColor, padding: "0 5px", fontWeight: 600 }}>
                  Rows
                </span>
                {rowPresets.map((preset) => {
                  const isActive = Math.abs(tableHeight - preset.height) <= 12;
                  return (
                    <button
                      key={preset.label}
                      type="button"
                      onClick={() => setTableHeight(preset.height)}
                      title={`Show ~${preset.label} rows`}
                      style={{
                        border: "none",
                        borderRadius: "5px",
                        padding: "2px 7px",
                        fontSize: "11px",
                        fontWeight: isActive ? 700 : 500,
                        cursor: "pointer",
                        background: isActive ? accentColor : "transparent",
                        color: isActive ? "#ffffff" : mutedColor,
                        transition: "all 0.12s ease",
                      }}
                    >
                      {preset.label}
                    </button>
                  );
                })}
              </div>
            )}
            {isLayoutCustomized && (
              <button
                type="button"
                onClick={resetLayout}
                title="Reset column widths, height, and panel width"
                style={{
                  border: `1px solid ${tableBorder}`,
                  background: headerBg,
                  color: mutedColor,
                  borderRadius: "6px",
                  padding: "2px 8px",
                  fontSize: "11px",
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                Reset
              </button>
            )}
          </div>
          <div style={{ position: "relative", minWidth: "180px", flex: "0 1 220px" }}>
            <span
              aria-hidden="true"
              style={{
                position: "absolute",
                left: "10px",
                top: "50%",
                transform: "translateY(-50%)",
                color: mutedColor,
                fontSize: "13px",
                pointerEvents: "none",
              }}
            >
              🔍
            </span>
            <input
              type="text"
              value={filterText}
              onChange={(e) => {
                setFilterText(e.target.value);
                setSelectedIndex(0);
              }}
              placeholder="Filter tickets"
              aria-label="Filter tickets"
              style={{
                width: "100%",
                boxSizing: "border-box",
                padding: "6px 10px 6px 30px",
                fontSize: "12.5px",
                borderRadius: "8px",
                border: `1px solid ${tableBorder}`,
                background: headerBg,
                color: textColor,
                outline: "none",
              }}
            />
          </div>
        </div>

        <div
          style={{
            overflowX: "auto",
            overflowY: hasManyTickets ? "auto" : "visible",
            maxHeight: hasManyTickets ? `${tableHeight}px` : "none",
          }}
        >
          <table
            style={{
              width: "100%",
              minWidth: `${minTableWidth}px`,
              tableLayout: "fixed",
              fontSize: "12.5px",
              borderCollapse: "collapse",
              color: textColor,
              background: tableBg,
            }}
          >
            <thead>
              <tr style={{ background: headerBg, textAlign: "left", color: mutedColor }}>
                {columns.map((col, colIdx) => {
                  const isResizingThis = activeResize === `col-${col.key}`;
                  return (
                    <th
                      key={col.key}
                      ref={(el) => {
                        thRefs.current[col.key] = el;
                      }}
                      style={{
                        padding: "9px 12px",
                        fontWeight: 600,
                        position: "sticky",
                        top: 0,
                        zIndex: 1,
                        background: headerBg,
                        boxShadow: `inset 0 -1px 0 ${tableBorder}`,
                        width: col.width ? `${col.width}px` : "auto",
                        whiteSpace: "nowrap",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        userSelect: "none",
                      }}
                    >
                      {col.label}
                      <span
                        role="separator"
                        aria-orientation="vertical"
                        aria-label={`Resize ${col.label} column`}
                        title="Drag to resize column (double-click to reset)"
                        onMouseDown={(e) => handleColResizeStart(col.key, col.minWidth, e)}
                        onDoubleClick={() =>
                          setColWidths((prev) => ({ ...prev, [col.key]: DEFAULT_COL_WIDTHS[col.key] }))
                        }
                        style={{
                          position: "absolute",
                          top: 0,
                          right: 0,
                          width: "8px",
                          height: "100%",
                          cursor: "col-resize",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          zIndex: 2,
                        }}
                      >
                        <span
                          style={{
                            width: "2px",
                            height: "55%",
                            borderRadius: "1px",
                            background: isResizingThis
                              ? handleHoverColor
                              : colIdx < columns.length - 1
                                ? tableBorder
                                : "transparent",
                            transition: "background 0.12s ease",
                          }}
                        />
                      </span>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {filteredTickets.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ padding: "16px", textAlign: "center", color: mutedColor }}>
                    No tickets match "{filterText}".
                  </td>
                </tr>
              ) : (
                filteredTickets.map((row, idx) => {
                  const ticketId = getFieldValue(row, ["ticketNo", "ticketId", "txnId", "id"]) || `T-${idx + 1}`;
                  const client = getFieldValue(row, ["clientName", "client"]) || "—";
                  const desc = getFieldValue(row, ["descriptionofTicket", "description", "name"]) || "—";
                  const priority = getFieldValue(row, ["priority"]);
                  const status = getFieldValue(row, ["ticketStatus", "status"]);
                  const isSelected = selectedIndex === idx;

                  return (
                    <tr
                      key={ticketId + idx}
                      onClick={() => setSelectedIndex(idx)}
                      style={{
                        cursor: "pointer",
                        borderBottom: `1px solid ${rowBorder}`,
                        background: isSelected ? selectedRowBg : tableBg,
                        color: textColor,
                        transition: "background 0.12s ease",
                      }}
                    >
                      <td
                        style={{
                          padding: "10px 12px",
                          fontWeight: 700,
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                        title={String(ticketId)}
                      >
                        <span
                          style={{
                            color: accentColor,
                            textDecoration: "underline",
                            textUnderlineOffset: "3px",
                          }}
                        >
                          {ticketId}
                        </span>
                      </td>
                      <td
                        style={{
                          padding: "10px 12px",
                          color: textColor,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                        title={String(client)}
                      >
                        {client}
                      </td>
                      <td
                        style={{
                          padding: "10px 12px",
                          color: textColor,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                        title={String(desc)}
                      >
                        {String(desc)}
                      </td>
                      <td
                        style={{
                          padding: "10px 12px",
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {priority ? renderPriorityBadge(priority, isDark) : "—"}
                      </td>
                      <td
                        style={{
                          padding: "10px 12px",
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {status ? renderStatusBadge(status, isDark) : "—"}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Bottom Vertical Resize Bar (only when > 5 tickets) */}
        {hasManyTickets && (
          <div
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize ticket table height"
            title="Drag up or down to resize table height (double-click to reset)"
            onMouseDown={handleHeightResizeStart}
            onDoubleClick={() => setTableHeight(DEFAULT_TABLE_HEIGHT)}
            style={{
              height: "10px",
              cursor: "ns-resize",
              background: headerBg,
              borderTop: `1px solid ${tableBorder}`,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              marginTop: "auto",
              flexShrink: 0,
            }}
          >
            <span
              style={{
                width: "36px",
                height: "3px",
                borderRadius: "999px",
                background: activeResize === "height" ? handleHoverColor : mutedColor,
                opacity: activeResize === "height" ? 1 : 0.45,
                transition: "background 0.12s ease, opacity 0.12s ease",
              }}
            />
          </div>
        )}
      </div>

      {/* Resizable Split Divider (Desktop / Side-by-Side) */}
      {activeTicket && !isNarrow && (
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize details panel width"
          title="Drag left or right to resize details panel (double-click to reset)"
          onMouseDown={handleDetailResizeStart}
          onDoubleClick={() => setDetailWidth(DEFAULT_DETAIL_WIDTH)}
          style={{
            width: "7px",
            cursor: "ew-resize",
            background: headerBg,
            borderLeft: `1px solid ${tableBorder}`,
            borderRight: `1px solid ${tableBorder}`,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
          }}
        >
          <span
            style={{
              width: "3px",
              height: "32px",
              borderRadius: "999px",
              background: activeResize === "detail" ? handleHoverColor : mutedColor,
              opacity: activeResize === "detail" ? 1 : 0.45,
              transition: "background 0.12s ease, opacity 0.12s ease",
            }}
          />
        </div>
      )}

      {/* Right Detail Pane */}
      {activeTicket && (
        <aside
          aria-label={`Details for ${activeTicketId}`}
          style={{
            flex: isNarrow ? "1 1 100%" : "0 0 auto",
            width: isNarrow ? "100%" : `${detailWidth}px`,
            maxHeight: isNarrow ? "320px" : `${tableHeight + 62}px`,
            overflowY: "auto",
            borderTop: isNarrow ? `1px solid ${tableBorder}` : "none",
            background: tableBg,
            padding: "14px 18px",
            display: "flex",
            flexDirection: "column",
            gap: "10px",
            boxSizing: "border-box",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
            <strong style={{ fontSize: "15px", color: textColor }}>{activeTicketId}</strong>
            <button
              type="button"
              onClick={() => setSelectedIndex(null)}
              aria-label="Close ticket details"
              style={{
                background: "transparent",
                border: "none",
                color: mutedColor,
                fontSize: "18px",
                lineHeight: 1,
                cursor: "pointer",
                padding: "2px 6px",
                borderRadius: "6px",
              }}
            >
              ×
            </button>
          </div>

          <div style={{ fontSize: "13.5px", fontWeight: 700, color: textColor, lineHeight: "1.4", paddingBottom: "10px", borderBottom: `1px solid ${tableBorder}` }}>
            {activeDescription || "No description recorded"}
          </div>

          <dl style={{ margin: 0, display: "grid", gap: "8px", fontSize: "12.5px" }}>
            {[
              ["Client", getFieldValue(activeTicket, ["clientName", "client"]) || "—"],
              ["Type", getFieldValue(activeTicket, ["typeofticket", "typeOfTicket", "type", "ticketType"]) || "—"],
              ["Assigned group", getFieldValue(activeTicket, ["assigntogroup", "group", "module"]) || "—"],
              ["Reported by", getFieldValue(activeTicket, ["reportedby", "createdname"]) || "—"],
              ["Reported", formatReported(activeTicket)],
              ["AMS instance", getFieldValue(activeTicket, ["ams"]) || "AMS"],
            ].map(([label, value]) => (
              <div key={label} style={{ display: "grid", gridTemplateColumns: "105px minmax(0, 1fr)", gap: "8px", alignItems: "start" }}>
                <dt style={{ color: mutedColor, fontWeight: 500 }}>{label}</dt>
                <dd style={{ margin: 0, color: textColor, fontWeight: 600, wordBreak: "break-word" }}>{String(value)}</dd>
              </div>
            ))}
          </dl>

          <details style={{ marginTop: "8px" }}>
            <summary style={{ cursor: "pointer", color: textColor, fontSize: "13px", fontWeight: 600 }}>
              All recorded ticket details
            </summary>
            <div style={{ marginTop: "10px" }}>
              <SingleTicketCard ticket={activeTicket} />
            </div>
          </details>

          {activeRemarks && (
            <div style={{ marginTop: "4px", padding: "8px 10px", background: headerBg, border: `1px solid ${tableBorder}`, borderRadius: "8px", fontSize: "12px" }}>
              <div style={{ color: mutedColor, fontWeight: 500, marginBottom: "2px" }}>Remarks / Resolution</div>
              <div style={{ color: textColor, wordBreak: "break-word" }}>{String(activeRemarks)}</div>
            </div>
          )}

          {activeScreenshot && String(activeScreenshot).includes("data:image/") && (
            <div>
              <div style={{ color: mutedColor, fontSize: "12px", fontWeight: 500, marginBottom: "4px" }}>Screenshot</div>
              <ImageThumbnail src={String(activeScreenshot)} alt={`Screenshot for ${activeTicketId}`} />
            </div>
          )}
        </aside>
      )}
    </div>
  );
};

/**
 * Custom Theme-Aware Markdown Renderer Component
 * - Renders WHITE text in Dark Mode, BLACK text in Light Mode
 * - Renders missing required field status/value in RED
 */
export const FormattedMarkdown = ({ text }) => {
  const isDark = useIsDark();
  if (!text) return null;

  const textColor = isDark ? "#ffffff" : "#000000";
  const tableBg = isDark ? "#0f172a" : "#ffffff";
  const headerBg = isDark ? "#1e293b" : "#f1f5f9";
  const tableBorder = isDark ? "#475569" : "#000000";
  const cellBorder = isDark ? "#334155" : "#e2e8f0";
  const altRowBg = isDark ? "#1e293b" : "#f8fafc";
  const missingRedColor = isDark ? "#f87171" : "#dc2626";

  const lines = String(text).split("\n");
  const elements = [];
  let inList = false;
  let listItems = [];
  let inTable = false;
  let tableRows = [];

  const flushList = (keyPrefix) => {
    if (inList && listItems.length > 0) {
      elements.push(
        <ul key={`${keyPrefix}-ul`} style={{ margin: "6px 0 8px 18px", padding: 0, color: textColor }}>
          {listItems.map((item, i) => (
            <li key={i} style={{ marginBottom: "4px", lineHeight: "1.5", color: textColor }}>
              {renderInlineMarkdown(item, isDark)}
            </li>
          ))}
        </ul>
      );
      listItems = [];
      inList = false;
    }
  };

  const flushTable = (keyPrefix) => {
    if (inTable && tableRows.length > 0) {
      const validRows = tableRows.filter(
        (r) => !r.every((cell) => /^[:\s-]+$/.test(cell.trim()))
      );

      if (validRows.length > 0) {
        const headerRow = validRows[0];
        const bodyRows = validRows.slice(1);

        elements.push(
          <div key={`${keyPrefix}-table-wrap`} style={{ overflowX: "auto", margin: "10px 0" }}>
            <table
              style={{
                width: "100%",
                borderCollapse: "collapse",
                fontSize: "12px",
                border: `1px solid ${tableBorder}`,
                color: textColor,
                background: tableBg,
                borderRadius: "4px",
              }}
            >
              <thead>
                <tr style={{ background: headerBg, borderBottom: `2px solid ${tableBorder}` }}>
                  {headerRow.map((cell, idx) => (
                    <th
                      key={idx}
                      style={{
                        padding: "8px 10px",
                        textAlign: "left",
                        fontWeight: 700,
                        color: textColor,
                        borderRight: idx < headerRow.length - 1 ? `1px solid ${tableBorder}` : "none",
                      }}
                    >
                      {renderInlineMarkdown(cell.trim(), isDark)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {bodyRows.map((row, rIdx) => (
                  <tr
                    key={rIdx}
                    style={{
                      borderBottom: `1px solid ${cellBorder}`,
                      background: rIdx % 2 === 0 ? tableBg : altRowBg,
                    }}
                  >
                    {row.map((cell, cIdx) => {
                      const cellTrimmed = cell.trim();
                      const isMissingStatusCell = /missing|required/i.test(cellTrimmed) && !/optional/i.test(cellTrimmed);
                      const isNotProvidedCell = /not\s+provided/i.test(cellTrimmed);
                      const isRedCell = isMissingStatusCell || isNotProvidedCell;

                      return (
                        <td
                          key={cIdx}
                          style={{
                            padding: "8px 10px",
                            color: isRedCell ? missingRedColor : textColor,
                            fontWeight: isMissingStatusCell ? 700 : (isNotProvidedCell ? 600 : 400),
                            fontStyle: isNotProvidedCell ? "italic" : "normal",
                            verticalAlign: "top",
                            borderRight: cIdx < row.length - 1 ? `1px solid ${cellBorder}` : "none",
                            lineHeight: "1.45",
                          }}
                        >
                          {renderInlineMarkdown(cellTrimmed, isDark)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      }

      tableRows = [];
      inTable = false;
    }
  };

  lines.forEach((line, index) => {
    const trimmed = line.trim();
    if (inList && !trimmed.startsWith("- ") && !trimmed.startsWith("* ")) {
      flushList(index);
    }

    const isTableLine = trimmed.startsWith("|") && (trimmed.endsWith("|") || trimmed.includes("|"));

    if (isTableLine) {
      flushList(index);
      if (!inTable) {
        inTable = true;
        tableRows = [];
      }
      let cells = trimmed.split("|");
      if (cells.length > 1) {
        if (cells[0].trim() === "") cells.shift();
        if (cells.length > 0 && cells[cells.length - 1].trim() === "") cells.pop();
        tableRows.push(cells);
      }
    } else {
      flushTable(index);

      if (trimmed.startsWith("### ")) {
        elements.push(
          <h4 key={index} style={{ margin: "10px 0 4px 0", fontSize: "14px", color: textColor, fontWeight: 700 }}>
            {renderInlineMarkdown(trimmed.replace(/^###\s+/, ""), isDark)}
          </h4>
        );
      } else if (trimmed.startsWith("## ")) {
        elements.push(
          <h3 key={index} style={{ margin: "12px 0 6px 0", fontSize: "15px", color: textColor, fontWeight: 700 }}>
            {renderInlineMarkdown(trimmed.replace(/^##\s+/, ""), isDark)}
          </h3>
        );
      } else if (trimmed.startsWith("# ")) {
        elements.push(
          <h2 key={index} style={{ margin: "14px 0 6px 0", fontSize: "16px", color: textColor, fontWeight: 700 }}>
            {renderInlineMarkdown(trimmed.replace(/^#\s+/, ""), isDark)}
          </h2>
        );
      } else if (trimmed === "---" || trimmed === "***" || trimmed === "___") {
        elements.push(
          <hr key={index} style={{ border: "none", borderTop: `1px solid ${tableBorder}`, margin: "10px 0" }} />
        );
      } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
        inList = true;
        listItems.push(trimmed.replace(/^[-*]\s+/, ""));
      } else if (trimmed.startsWith("> ")) {
        elements.push(
          <blockquote
            key={index}
            style={{
              margin: "8px 0",
              padding: "8px 12px",
              borderLeft: `4px solid ${missingRedColor}`,
              background: isDark ? "rgba(30, 41, 59, 0.8)" : "#f8fafc",
              borderRadius: "0 4px 4px 0",
              fontSize: "12px",
              color: textColor,
              borderTop: `1px solid ${cellBorder}`,
              borderRight: `1px solid ${cellBorder}`,
              borderBottom: `1px solid ${cellBorder}`,
            }}
          >
            {renderInlineMarkdown(trimmed.replace(/^>\s+/, ""), isDark)}
          </blockquote>
        );
      } else if (trimmed === "") {
        // empty line
      } else {
        elements.push(
          <p key={index} style={{ margin: "4px 0", lineHeight: "1.5", color: textColor }}>
            {renderInlineMarkdown(line, isDark)}
          </p>
        );
      }
    }
  });

  flushList("end");
  flushTable("end");

  return <div style={{ color: textColor }}>{elements}</div>;
};

/**
 * Helper to replace **bold**, *italic*, `code`, and inline formatting in strings
 * - Automatically renders missing required fields and warnings in RED
 */
const renderInlineMarkdown = (textStr, isDark) => {
  if (!textStr) return "";

  if (typeof textStr === "string" && (textStr.includes("data:image/") || textStr.includes('<img src="data:image/'))) {
    return <ImageThumbnail src={textStr} />;
  }

  const textColor = isDark ? "#ffffff" : "#000000";
  const missingRedColor = isDark ? "#f87171" : "#dc2626";

  const parts = [];
  const regex = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let lastIdx = 0;
  let match;

  while ((match = regex.exec(textStr)) !== null) {
    if (match.index > lastIdx) {
      const preceding = textStr.substring(lastIdx, match.index);
      if (preceding.includes("data:image/")) {
        parts.push(<ImageThumbnail key={`img-${lastIdx}`} src={preceding} />);
      } else {
        parts.push(preceding);
      }
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      const inner = token.slice(2, -2);
      const isMissingToken = /missing|required|not provided/i.test(inner) && !/optional/i.test(inner);
      parts.push(
        <strong
          key={match.index}
          style={{
            color: isMissingToken ? missingRedColor : textColor,
            fontWeight: 700,
          }}
        >
          {inner}
        </strong>
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      const inner = token.slice(1, -1);
      if (inner.includes("data:image/")) {
        parts.push(<ImageThumbnail key={match.index} src={inner} />);
      } else {
        parts.push(
          <code
            key={match.index}
            style={{
              background: isDark ? "rgba(255, 255, 255, 0.12)" : "#f1f5f9",
              border: `1px solid ${isDark ? "rgba(255, 255, 255, 0.25)" : "#cbd5e1"}`,
              padding: "1px 5px",
              borderRadius: "3px",
              fontSize: "11px",
              color: textColor,
              fontWeight: 600,
              fontFamily: "monospace",
            }}
          >
            {inner}
          </code>
        );
      }
    } else if (token.startsWith("*") && token.endsWith("*")) {
      const inner = token.slice(1, -1);
      const isMissingToken = /not provided|missing/i.test(inner);
      parts.push(
        <em
          key={match.index}
          style={{
            color: isMissingToken ? missingRedColor : textColor,
            fontStyle: "italic",
            fontWeight: isMissingToken ? 600 : 400,
          }}
        >
          {inner}
        </em>
      );
    }
    lastIdx = regex.lastIndex;
  }

  if (lastIdx < textStr.length) {
    const trailing = textStr.substring(lastIdx);
    if (trailing.includes("data:image/")) {
      parts.push(<ImageThumbnail key={`img-tail`} src={trailing} />);
    } else {
      parts.push(trailing);
    }
  }

  return parts;
};

export default FormattedMarkdown;
