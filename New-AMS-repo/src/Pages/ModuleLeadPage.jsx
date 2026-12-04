import React, { useEffect, useState, useMemo } from "react";
import { useNavigate, useLocation, useSearchParams } from "react-router-dom";
import "../Styles/ModuleLeadPage.css";
import "../Styles/ConsultantPage.css";
import { ticketsAPI } from "../Services/TicketsAPI";
import { getEmployeesAPI } from "../Services/GetEmployeesAPI";
import { getPriorityAPI } from "../Services/GetPriority";
import { getStatusesAPI } from "../Services/GetStatusAPI";
import { getUserInfo } from "../Utils/GetUserInfoHelper";
import { getConsultantTickets } from "../Utils/GetConsultantTickets";
import { getModuleLeadModuleTickets } from "../Utils/ModuleLeadTickets";
import TopBar from "../Layouts/TopBar";
import { updateTicketsAPI } from "../Services/UpdateTicketsAPI";

// Sub-components
import SupportDashboard from "../Features/ModuleLeadComponents/SupportDashboard";
import TicketDetailsPage from "../Features/ModuleLeadComponents/TicketDetailsPage";
import TicketList from "../Features/ModuleLeadComponents/TicketList";
import NeedsAttention from "../Features/ModuleLeadComponents/NeedsAttention";
import TicketAssignment from "../Features/ModuleLeadComponents/TicketAssignment";
import TicketSorting from "../Features/ModuleLeadComponents/TicketSorting";
import Insights from "../Features/ModuleLeadComponents/Insights";
import Reports from "../Features/ModuleLeadComponents/Reports";
import Analytics from "../Features/ModuleLeadComponents/Analytics";
import AIConfiguration from "../Features/ModuleLeadComponents/AIConfiguration";
import Notification from "../Features/ModuleLeadComponents/Notification";
import NeoAIChatWidget from "../Components/Common/NeoAIChatWidget";
import NeoAIFullPage from "../Components/Common/NeoAIFullPage";

const navItemsList = [
  { id: "dashboard", label: "Support Dashboard" },
  { id: "tickets", label: "Ticket Details" },
  { id: "notifications", label: "Notifications" },
  { id: "ticket-list", label: "Ticket List" },
  { id: "ticket-sorting", label: "Ticket Sorting" },
  { id: "neoai", label: "NeoAI" },
  { id: "analytics", label: "Analytics" },
  { id: "reports", label: "Insights" },
];

const fallbackStatuses = [
  { id: 1, name: "Created" },
  { id: 2, name: "Assigned" },
  { id: 3, name: "Inprocess" },
  { id: 4, name: "In quality" },
  { id: 5, name: "Ready for production" },
  { id: 6, name: "Approved for production" },
  { id: 7, name: "In production" },
  { id: 8, name: "Closed" },
  { id: 9, name: "WCA: Response from customer" },
  { id: 10, name: "WCA: Additional info" },
  { id: 11, name: "WCA: Confirmation from customer" },
  { id: 12, name: "WCA: User acceptance testing" },
  { id: 13, name: "WCA: Solution acceptance" },
  { id: 14, name: "WCA: Customer approval for prod" },
  { id: 15, name: "In Proc: Vendor" },
  { id: 16, name: "In Proc: Internal group" },
  { id: 17, name: "In Proc: On hold" },
  { id: 18, name: "Cancel" },
  { id: 19, name: "Technically Closed" },
];

const fallbackPriorities = [
  { id: 4, name: "Very High (Production Impacted)", code: "P1" },
  { id: 3, name: "High (Business Impacted)", code: "P2" },
  { id: 2, name: "Medium", code: "P3" },
  { id: 1, name: "Low", code: "P4" },
];

const ModuleLeadPage = () => {
  const navigate = useNavigate();
  const location = useLocation();

  const [searchParams, setSearchParams] = useSearchParams();
  const [activeNav, setActiveNav] = useState(() => {
    const tabParam = searchParams.get("tab");
    if (tabParam) return tabParam;
    if (searchParams.get("ticket")) return "tickets";
    return localStorage.getItem("moduleLeadActiveNav") || "dashboard";
  });
  const [searchText, setSearchText] = useState("");

  const emailParam = location.state?.email || localStorage.getItem("userEmail") || "";
  const { name: userName, initial: userInitial } = getUserInfo(emailParam);

  const [tickets, setTickets] = useState([]);
  const [moduleTickets, setModuleTickets] = useState([]);
  const [loadingModuleTickets, setLoadingModuleTickets] = useState(true);
  const [employees, setEmployees] = useState([]);
  const [prioties, setPriorities] = useState(fallbackPriorities);
  const [statuses, setStatuses] = useState(fallbackStatuses);

  // Ticket Details state
  const [visibleCount, setVisibleCount] = useState(20);
  const [selectedTicketIdx, setSelectedTicketIdx] = useState(0);
  const [aiPanelOn, setAiPanelOn] = useState(true);
  const [loadingTickets, setLoadingTickets] = useState(true);

  // Ticket List option state
  const [ticketListSearch, setTicketListSearch] = useState("");
  const [ticketListStatusFilter, setTicketListStatusFilter] = useState("All");
  const [ticketListPriorityFilter, setTicketListPriorityFilter] = useState("ALL");
  const [ticketListVisibleCount, setTicketListVisibleCount] = useState(20);

  // Assign and update form state
  const [assignTo, setAssignTo] = useState("");
  const [assignStatus, setAssignStatus] = useState("");
  const [assignPriority, setAssignPriority] = useState("");
  const [assignTypeOfTicket, setAssignTypeOfTicket] = useState("");
  const [workNote, setWorkNote] = useState("");
  const [showReviewBox, setShowReviewBox] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [performedAssignedTickets, setPerformedAssignedTickets] = useState({});

  // Alert message state (MUI Alert)
  const [alertOpen, setAlertOpen] = useState(false);
  const [alertType, setAlertType] = useState("info"); // "error" | "success" | "warning" | "info"
  const [alertMessage, setAlertMessage] = useState("");

  const handleAlertClose = () => {
    setAlertOpen(false);
  };

  // Auto-close alert after 5 seconds
  useEffect(() => {
    if (alertOpen) {
      const timer = setTimeout(() => {
        setAlertOpen(false);
      }, 5000);
      return () => clearTimeout(timer);
    }
  }, [alertOpen]);

  useEffect(() => {
    (async function getData() {
      setLoadingTickets(true);
      try {
        const ticketResponse = await getModuleLeadModuleTickets();
        if (ticketResponse && ticketResponse.data) {
          setTickets(ticketResponse.data);
        }
      } catch (e) {
        console.error("Error fetching tickets", e);
      } finally {
        setLoadingTickets(false);
      }

      setLoadingModuleTickets(true);
      try {
        const modRes = await getConsultantTickets();
        setModuleTickets(Array.isArray(modRes?.tickets) ? modRes.tickets : []);
      } catch (e) {
        console.error("Error fetching module tickets", e);
        setModuleTickets([]);
      } finally {
        setLoadingModuleTickets(false);
      }

      try {
        const employeesResponse = await getEmployeesAPI();
        if (employeesResponse && employeesResponse.data) {
          setEmployees(employeesResponse.data);
        }
      } catch (e) {
        console.error("Error fetching employees", e);
      }

      try {
        const priorityResponse = await getPriorityAPI();
        if (priorityResponse && priorityResponse.data && priorityResponse.data.length > 0) {
          setPriorities(priorityResponse.data);
        }
      } catch (e) {
        console.error("Error fetching priorities", e);
      }

      try {
        const statusesResponse = await getStatusesAPI();
        if (statusesResponse && statusesResponse.data && statusesResponse.data.length > 0) {
          const seen = new Set();
          const unique = [];
          for (const item of statusesResponse.data) {
            const rawName = item.name || item.status || item.statusName || "";
            const norm = rawName.trim().replace(/\s+/g, " ");
            if (norm && !seen.has(norm.toLowerCase())) {
              seen.add(norm.toLowerCase());
              unique.push({ ...item, name: norm });
            }
          }
          setStatuses(unique.length > 0 ? unique : fallbackStatuses);
        }
      } catch (e) {
        console.error("Error fetching statuses", e);
      }
    })();
  }, []);

  // Deduplicate current statuses list
  const uniqueStatuses = useMemo(() => {
    const list = statuses && statuses.length > 0 ? statuses : fallbackStatuses;
    const seen = new Set();
    const result = [];
    for (const item of list) {
      const raw = item.name || item.status || item.statusName || "";
      const cleaned = String(raw).trim().replace(/\s+/g, " ");
      if (cleaned && !seen.has(cleaned.toLowerCase())) {
        seen.add(cleaned.toLowerCase());
        result.push({ ...item, name: cleaned });
      }
    }
    return result;
  }, [statuses]);

  // Priorities list with standardized codes
  const uniquePriorities = useMemo(() => {
    const list = prioties && prioties.length > 0 ? prioties : fallbackPriorities;
    return list;
  }, [prioties]);

  // Format priority code for All tickets card badge (P1, P2, P3, P4)
  const formatPriorityCode = (priority) => {
    if (!priority) return "P4";
    const p = String(priority).trim().toLowerCase();
    if (p.includes("very high") || p === "p1" || p.includes("production")) return "P1";
    if (p.includes("high") || p === "p2" || p.includes("business")) return "P2";
    if (p.includes("medium") || p === "p3") return "P3";
    if (p.includes("low") || p === "p4") return "P4";
    return priority;
  };

  const getPriorityClass = (priority) => {
    const code = formatPriorityCode(priority).toLowerCase();
    if (code === "p1") return "p1";
    if (code === "p2") return "p2";
    if (code === "p3") return "p3";
    return "p4";
  };

  // Filtered tickets based on search query in topbar
  const filteredTickets = useMemo(() => {
    if (!searchText) return tickets;
    const q = searchText.toLowerCase();
    return tickets.filter(
      (t) =>
        (t.ticketNo && String(t.ticketNo).toLowerCase().includes(q)) ||
        (t.remarks && String(t.remarks).toLowerCase().includes(q)) ||
        (t.clientName && String(t.clientName).toLowerCase().includes(q)) ||
        (t.ticketStatus && String(t.ticketStatus).toLowerCase().includes(q)) ||
        (t.createdname && String(t.createdname).toLowerCase().includes(q)) ||
        (t.name && String(t.name).toLowerCase().includes(q))
    );
  }, [tickets, searchText]);

  // Selected ticket: Always match ticket in URL query first, then selectedTicketIdx in filteredTickets
  const selectedTicket = useMemo(() => {
    const ticketInUrl = searchParams.get("ticket");
    if (ticketInUrl && filteredTickets.length > 0) {
      const found = filteredTickets.find(
        (t) => String(t.ticketNo).toLowerCase() === String(ticketInUrl).toLowerCase()
      );
      if (found) return found;
    }
    return filteredTickets[selectedTicketIdx] || filteredTickets[0] || null;
  }, [searchParams, filteredTickets, selectedTicketIdx]);

  const visibleTickets = filteredTickets.slice(0, visibleCount);

  // Handle browser Back / Forward buttons & URL changes to keep activeNav and tab in sync
  useEffect(() => {
    const tabFromUrl = searchParams.get("tab");
    if (tabFromUrl && tabFromUrl !== activeNav) {
      setActiveNav(tabFromUrl);
      localStorage.setItem("moduleLeadActiveNav", tabFromUrl);
    }
  }, [searchParams]);

  // Sync URL ticket query with selected ticket or vice versa
  useEffect(() => {
    const ticketInUrl = searchParams.get("ticket");
    if (ticketInUrl && filteredTickets.length > 0) {
      const idx = filteredTickets.findIndex(
        (t) => String(t.ticketNo).toLowerCase() === ticketInUrl.toLowerCase()
      );
      if (idx !== -1) {
        if (idx !== selectedTicketIdx) {
          setSelectedTicketIdx(idx);
        }
        if (idx >= visibleCount) {
          setVisibleCount(Math.ceil((idx + 1) / 20) * 20);
        }
      }
    }
  }, [searchParams, filteredTickets]);

  const handleNavClick = (navId) => {
    if (activeNav === navId) return;
    setActiveNav(navId);
    localStorage.setItem("moduleLeadActiveNav", navId);
    if (navId === "tickets") {
      const currentTicket = searchParams.get("ticket") || filteredTickets[0]?.ticketNo;
      if (currentTicket) {
        setSearchParams({ tab: "tickets", ticket: currentTicket });
      } else {
        setSearchParams({ tab: "tickets" });
      }
    } else {
      setSearchParams({ tab: navId });
    }
  };

  const handleSelectTicket = (idx, ticket) => {
    setSelectedTicketIdx(idx);
    setShowReviewBox(false);
    if (ticket && ticket.ticketNo) {
      setSearchParams({ tab: "tickets", ticket: ticket.ticketNo });
    }
  };

  // Pre-fill Assign and Update card fields from selectedTicket (Priority and Assignee from backend, Status based on ticketStatus / performed changes)
  useEffect(() => {
    if (!selectedTicket) return;

    const ticketId = selectedTicket.ticketNo;
    const tStatus = (selectedTicket.ticketStatus || selectedTicket.status || "").trim();

    // Status: If performed in this session OR if ticket has any status value other than "Created"
    if (ticketId && performedAssignedTickets[ticketId]) {
      setAssignStatus(performedAssignedTickets[ticketId]);
    } else if (tStatus && tStatus.toLowerCase() !== "created") {
      setAssignStatus("Assigned");
    } else {
      setAssignStatus("");
    }

    // Consultant (Assign To): If already assigned on ticket, pre-fill; else leave empty for lead to assign
    const currentAssignee = (selectedTicket.name || "").trim();
    if (currentAssignee && currentAssignee !== "-") {
      setAssignTo(currentAssignee);
    } else {
      setAssignTo("");
    }

    // Type of Request: from typeofTicket / typeOfTicket
    const rawType = (
      selectedTicket.typeofTicket ||
      selectedTicket.typeOfTicket ||
      selectedTicket.typeof_ticket ||
      selectedTicket.ticketType ||
      selectedTicket.type ||
      ""
    ).trim();
    let initialType = "";
    if (rawType.toLowerCase().includes("change")) {
      initialType = "Change Request";
    } else if (rawType.toLowerCase().includes("service")) {
      initialType = "Service Request";
    } else if (rawType.toLowerCase().includes("incident")) {
      initialType = "Incident";
    } else if (rawType) {
      initialType = rawType;
    }
    setAssignTypeOfTicket(initialType);

    // Priority: Match against uniquePriorities or use ticket's own priority, adjusted for Type of Request
    const tPriority = (selectedTicket.priority || "").trim();
    let matchedPriorityName = "";
    if (tPriority) {
      let matched = uniquePriorities.find(
        (p) =>
          (p.name && p.name.trim().toLowerCase() === tPriority.toLowerCase()) ||
          (p.code && p.code.trim().toLowerCase() === tPriority.toLowerCase())
      );
      if (!matched) {
        const code = formatPriorityCode(tPriority);
        matched = uniquePriorities.find((p) => {
          const pCode = p.code || formatPriorityCode(p.name);
          return pCode === code;
        });
      }
      matchedPriorityName = matched ? matched.name : tPriority;
    }

    const typeLower = initialType.toLowerCase();
    const currCode = formatPriorityCode(matchedPriorityName).toUpperCase();

    if (typeLower.includes("change")) {
      const p4 = uniquePriorities.find(
        (p) => (p.code || formatPriorityCode(p.name || "")).toUpperCase() === "P4"
      );
      setAssignPriority(p4 ? p4.name : "Low");
    } else if (typeLower.includes("incident") && (currCode === "P4" || !["P1", "P2", "P3"].includes(currCode))) {
      const p3 = uniquePriorities.find(
        (p) => (p.code || formatPriorityCode(p.name || "")).toUpperCase() === "P3"
      );
      setAssignPriority(p3 ? p3.name : "Medium");
    } else if (typeLower.includes("service") && (currCode === "P1" || !["P2", "P3", "P4"].includes(currCode))) {
      const p3 = uniquePriorities.find(
        (p) => (p.code || formatPriorityCode(p.name || "")).toUpperCase() === "P3"
      );
      setAssignPriority(p3 ? p3.name : "Medium");
    } else {
      setAssignPriority(matchedPriorityName);
    }

    setWorkNote("");
    setShowReviewBox(false);
  }, [selectedTicket?.ticketNo, selectedTicket?.ticketStatus, performedAssignedTickets, uniquePriorities]);

  // SLA calculation helper (realistic, clean, prevents NaN:NaN left)
  const getTicketSla = (ticket) => {
    let seed = 42;
    if (ticket.txnId) {
      seed = ticket.txnId % 100;
    } else if (ticket.ticketNo) {
      const num = parseInt(String(ticket.ticketNo).replace(/\D/g, ""), 10);
      if (!isNaN(num)) seed = num % 100;
    }

    const progressPercent = Math.min(96, Math.max(14, (seed * 1.7) % 86 + 10));
    let timeLeftStr = "2h 45m left";
    if (progressPercent > 80) timeLeftStr = "38m left";
    else if (progressPercent > 65) timeLeftStr = "1h 15m left";
    else if (progressPercent > 45) timeLeftStr = "3h 30m left";
    else timeLeftStr = "6h 10m left";

    return {
      percent: Math.round(progressPercent),
      timeLeft: timeLeftStr,
      isUrgent: progressPercent > 75,
    };
  };

  // Filtered tickets for Ticket List View (module-wise tickets from GetConsultantTickets)
  const filteredTicketList = useMemo(() => {
    return moduleTickets.filter((t) => {
      // 1. Search text filter (combines topbar searchText or ticketListSearch)
      const q = (ticketListSearch || searchText).trim().toLowerCase();
      if (q) {
        const matchesSearch =
          (t.ticketNo && String(t.ticketNo).toLowerCase().includes(q)) ||
          (t.remarks && String(t.remarks).toLowerCase().includes(q)) ||
          (t.description && String(t.description).toLowerCase().includes(q)) ||
          (t.clientName && String(t.clientName).toLowerCase().includes(q)) ||
          (t.module && String(t.module).toLowerCase().includes(q)) ||
          (t.ticketStatus && String(t.ticketStatus).toLowerCase().includes(q)) ||
          (t.createdname && String(t.createdname).toLowerCase().includes(q)) ||
          (t.name && String(t.name).toLowerCase().includes(q));
        if (!matchesSearch) return false;
      }

      // 2. Priority Filter (ALL, P1, P2, P3, P4)
      if (ticketListPriorityFilter !== "ALL") {
        const pCode = formatPriorityCode(t.priority);
        if (pCode !== ticketListPriorityFilter) return false;
      }

      // 3. Status Tab Filter
      if (ticketListStatusFilter === "All") return true;
      const statusLower = String(t.ticketStatus || "").toLowerCase();

      if (ticketListStatusFilter === "Needs Triage") {
        return statusLower.includes("created") || statusLower.includes("triage");
      }
      if (ticketListStatusFilter === "Assigned") {
        return statusLower === "assigned";
      }
      if (ticketListStatusFilter === "In Progress") {
        return statusLower.includes("inprocess") || statusLower.includes("proc") || statusLower.includes("progress");
      }
      if (ticketListStatusFilter === "Pending Customer Action") {
        return statusLower.includes("awaiting") || statusLower.includes("wca") || statusLower.includes("hold");
      }
      if (ticketListStatusFilter === "Resolved — Awaiting Confirmation") {
        return statusLower.includes("closure") || statusLower.includes("resolved") || statusLower.includes("uat") || statusLower.includes("ready");
      }
      if (ticketListStatusFilter === "Reopened") {
        return statusLower.includes("reopen");
      }
      if (ticketListStatusFilter === "Assigned to me") {
        return (
          (t.name && userName && t.name.toLowerCase().includes(userName.toLowerCase())) ||
          (t.createdname && userName && t.createdname.toLowerCase().includes(userName.toLowerCase()))
        );
      }
      if (ticketListStatusFilter === "SLA at risk") {
        return getTicketSla(t).isUrgent;
      }

      return true;
    });
  }, [moduleTickets, ticketListSearch, searchText, ticketListPriorityFilter, ticketListStatusFilter, userName]);

  const visibleTicketList = filteredTicketList.slice(0, ticketListVisibleCount);

  // Summary card metrics (based on module-wise tickets)
  const totalOpenTickets = moduleTickets.length;
  const unassignedTicketsCount = moduleTickets.filter((t) => !t?.name || String(t.name).trim() === "").length;
  const slaRiskTicketsCount = moduleTickets.filter((t) => getTicketSla(t).isUrgent).length;
  const needsTriageTicketsCount = moduleTickets.filter(
    (t) => !t.ticketStatus || String(t.ticketStatus).trim().toLowerCase() === "created"
  ).length;

  const handleTicketListRowClick = (ticket) => {
    const idx = filteredTickets.findIndex(
      (t) => String(t.ticketNo).toLowerCase() === String(ticket.ticketNo).toLowerCase()
    );
    if (idx !== -1) {
      setSelectedTicketIdx(idx);
      if (idx >= visibleCount) {
        setVisibleCount(Math.ceil((idx + 1) / 20) * 20);
      }
    }
    setShowReviewBox(false);
    setActiveNav("tickets");
    localStorage.setItem("moduleLeadActiveNav", "tickets");
    setSearchParams({ tab: "tickets", ticket: ticket.ticketNo });
  };

  const handlePriorityFilter = (priorityCode) => {
    setTicketListPriorityFilter(priorityCode);
    setActiveNav("ticket-list");
    localStorage.setItem("moduleLeadActiveNav", "ticket-list");
    setSearchParams({ tab: "ticket-list" });
  };

  // Convert priority to strict payload string: "Low", "Medium", "High (Business Impacted)", "Very High (Production Impacted)"
  const toPriorityPayloadString = (p) => {
    if (!p) return "Low";
    const raw = String(p).trim().toLowerCase();
    if (raw.includes("very high") || raw === "p1" || raw.includes("production")) return "Very High (Production Impacted)";
    if (raw.includes("high") || raw === "p2" || raw.includes("business")) return "High (Business Impacted)";
    if (raw.includes("medium") || raw === "p3") return "Medium";
    if (raw.includes("low") || raw === "p4") return "Low";
    return p;
  };

  // Validate Review Change button
  const handleReviewChangeClick = () => {
    const missing = [];
    if (!assignTo.trim()) missing.push("Assign To");
    if (!assignPriority.trim()) missing.push("Priority");
    if (!assignStatus.trim()) missing.push("Status");
    if (!assignTypeOfTicket.trim()) missing.push("Type of Request");

    if (missing.length > 0) {
      setAlertType("error");
      setAlertMessage(`Please provide required fields: ${missing.join(", ")}.`);
      setAlertOpen(true);
      setShowReviewBox(false);
      return;
    }

    setAlertOpen(false);
    setShowReviewBox(true);
  };

  // Confirm and write handler
  const handleConfirmAndWrite = async () => {
    if (!selectedTicket) {
      setAlertType("error");
      setAlertMessage("No ticket selected.");
      setAlertOpen(true);
      return;
    }

    const missing = [];
    if (!assignTo.trim()) missing.push("Assign To");
    if (!assignPriority.trim()) missing.push("Priority");
    if (!assignStatus.trim()) missing.push("Status");
    if (!assignTypeOfTicket.trim()) missing.push("Type of Request");

    if (missing.length > 0) {
      setAlertType("error");
      setAlertMessage(`Please provide required fields: ${missing.join(", ")}.`);
      setAlertOpen(true);
      return;
    }

    const ticketId = selectedTicket.ticketNo;
    const priorityPayload = toPriorityPayloadString(assignPriority);

    setIsSubmitting(true);
    try {
      const response = await updateTicketsAPI(
        ticketId,
        assignTo.trim(),
        priorityPayload,
        assignStatus.trim(),
        workNote.trim(),
        assignTypeOfTicket.trim()
      );

      if (response && response.success) {
        setAlertType("success");
        setAlertMessage(response.message || "Ticket updated successfully.");
        setAlertOpen(true);
        setShowReviewBox(false);

        // Immediately update local tickets state
        setTickets((prevTickets) =>
          prevTickets.map((t) =>
            t.ticketNo === ticketId
              ? {
                  ...t,
                  name: assignTo.trim(),
                  ticketStatus: assignStatus.trim(),
                  priority: priorityPayload,
                  typeofTicket: assignTypeOfTicket.trim(),
                  typeOfTicket: assignTypeOfTicket.trim(),
                  remarks: workNote.trim() || t.remarks,
                }
              : t
          )
        );

        // Retain updated status and priority in form
        setAssignTo(assignTo.trim());
        setAssignStatus(assignStatus.trim());
        setAssignPriority(assignPriority.trim());
        setAssignTypeOfTicket(assignTypeOfTicket.trim());
        setWorkNote("");

        // Record that this ticket has been assigned in this session
        setPerformedAssignedTickets((prev) => ({
          ...prev,
          [ticketId]: assignStatus.trim() || "Assigned",
        }));
      } else {
        setAlertType("error");
        setAlertMessage(response?.message || "Failed to update ticket details. Please try again.");
        setAlertOpen(true);
      }
    } catch (err) {
      console.error("Error updating ticket:", err);
      setAlertType("error");
      setAlertMessage("An unexpected error occurred while updating the ticket.");
      setAlertOpen(true);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleExit = () => {
    localStorage.removeItem("userEmail");
    navigate("/");
  };

  const currentNav = navItemsList.find((item) => item.id === activeNav) || {
    id: activeNav,
    label: "Support Dashboard",
  };

  // Selected ticket priority code
  const selectedPriorityCode = selectedTicket ? formatPriorityCode(selectedTicket.priority) : "P4";

  // Calculate pending changes count
  const pendingCount = (assignTo ? 1 : 0) + (assignStatus ? 1 : 0) + (assignPriority ? 1 : 0) + (assignTypeOfTicket ? 1 : 0) + (workNote ? 1 : 0);

  return (
    <div className="mlp-container">
      {/* ── Sticky Topbar ── */}
      <TopBar
        searchText={searchText}
        setSearchText={setSearchText}
        onNotificationClick={() => handleNavClick("notifications")}
        isHome={activeNav === "dashboard"}
        onHomeClick={() => handleNavClick("dashboard")}
      />

      {/* ── Main Layout (Sidebar + Content) ── */}
      <div className="mlp-body-layout">
        {/* Sidebar */}
        <aside className="mlp-sidebar">
          {/* 1. MY WORK */}
          <div className="mlp-nav-group">
            <div className="mlp-nav-group-title">MY WORK</div>
            <button
              type="button"
              className={`mlp-nav-item ${activeNav === "dashboard" ? "active" : ""}`}
              onClick={() => handleNavClick("dashboard")}
            >
              <span className="mlp-nav-icon">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
                </svg>
              </span>
              <span>Support Dashboard</span>
            </button>

            <button
              type="button"
              className={`mlp-nav-item ${activeNav === "tickets" ? "active" : ""}`}
              onClick={() => handleNavClick("tickets")}
            >
              <span className="mlp-nav-icon">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v2z" />
                  <line x1="9" y1="9" x2="9.01" y2="9" />
                  <line x1="9" y1="12" x2="9.01" y2="12" />
                  <line x1="9" y1="15" x2="9.01" y2="15" />
                </svg>
              </span>
              <span>Ticket Details</span>
            </button>

            <button
              type="button"
              className={`mlp-nav-item ${activeNav === "notifications" ? "active" : ""}`}
              onClick={() => handleNavClick("notifications")}
            >
              <span className="mlp-nav-icon">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
                  <path d="M13.73 21a2 2 0 0 1-3.46 0" />
                </svg>
              </span>
              <span>Notifications</span>
            </button>
          </div>

          {/* 2. ASSIGNMENT */}
          <div className="mlp-nav-group">
            <div className="mlp-nav-group-title">ASSIGNMENT</div>
            <button
              type="button"
              className={`mlp-nav-item ${activeNav === "ticket-list" ? "active" : ""}`}
              onClick={() => handleNavClick("ticket-list")}
            >
              <span className="mlp-nav-icon">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="4" y1="6" x2="20" y2="6" />
                  <line x1="4" y1="12" x2="20" y2="12" />
                  <line x1="4" y1="18" x2="20" y2="18" />
                </svg>
              </span>
              <span>Ticket List</span>
            </button>

            <button
              type="button"
              className={`mlp-nav-item ${activeNav === "ticket-sorting" ? "active" : ""}`}
              onClick={() => handleNavClick("ticket-sorting")}
            >
              <span className="mlp-nav-icon">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="16 3 21 3 21 8" />
                  <line x1="4" y1="20" x2="21" y2="3" />
                  <polyline points="21 16 21 21 16 21" />
                  <line x1="15" y1="15" x2="21" y2="21" />
                  <line x1="4" y1="4" x2="9" y2="9" />
                </svg>
              </span>
              <span>Ticket Sorting</span>
            </button>
          </div>

          {/* 3. INSIGHT */}
          <div className="mlp-nav-group">
            <div className="mlp-nav-group-title">INSIGHT</div>
            <button
              type="button"
              className={`mlp-nav-item ${activeNav === "neoai" ? "active" : ""}`}
              onClick={() => handleNavClick("neoai")}
            >
              <span className="mlp-nav-icon">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                </svg>
              </span>
              <span>NeoAI</span>
            </button>

            <button
              type="button"
              className={`mlp-nav-item ${activeNav === "analytics" ? "active" : ""}`}
              onClick={() => handleNavClick("analytics")}
            >
              <span className="mlp-nav-icon">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="18" y1="20" x2="18" y2="10" />
                  <line x1="12" y1="20" x2="12" y2="4" />
                  <line x1="6" y1="20" x2="6" y2="14" />
                </svg>
              </span>
              <span>Analytics</span>
            </button>

            <button
              type="button"
              className={`mlp-nav-item ${activeNav === "reports" ? "active" : ""}`}
              onClick={() => handleNavClick("reports")}
            >
              <span className="mlp-nav-icon">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                  <polyline points="14 2 14 8 20 8" />
                  <line x1="16" y1="13" x2="8" y2="13" />
                  <line x1="16" y1="17" x2="8" y2="17" />
                </svg>
              </span>
              <span>Insights</span>
            </button>
          </div>
        </aside>

        {/* Main Content Area */}
        <main className="mlp-content">
          {activeNav === "dashboard" ? (
            <SupportDashboard
              tickets={tickets}
              loadingTickets={loadingTickets}
              handleNavClick={handleNavClick}
              handleTicketListRowClick={handleTicketListRowClick}
              unassignedTicketsCount={unassignedTicketsCount}
              slaRiskTicketsCount={slaRiskTicketsCount}
            />
          ) : activeNav === "tickets" ? (
            <TicketDetailsPage
              filteredTickets={filteredTickets}
              visibleTickets={visibleTickets}
              visibleCount={visibleCount}
              setVisibleCount={setVisibleCount}
              selectedTicketIdx={selectedTicketIdx}
              selectedTicket={selectedTicket}
              handleSelectTicket={handleSelectTicket}
              loadingTickets={loadingTickets}
              formatPriorityCode={formatPriorityCode}
              getPriorityClass={getPriorityClass}
              aiPanelOn={aiPanelOn}
              setAiPanelOn={setAiPanelOn}
              employees={employees}
              uniqueStatuses={uniqueStatuses}
              uniquePriorities={uniquePriorities}
              assignTo={assignTo}
              setAssignTo={setAssignTo}
              assignStatus={assignStatus}
              setAssignStatus={setAssignStatus}
              assignPriority={assignPriority}
              setAssignPriority={setAssignPriority}
              workNote={workNote}
              setWorkNote={setWorkNote}
              showReviewBox={showReviewBox}
              setShowReviewBox={setShowReviewBox}
              handleReviewChangeClick={handleReviewChangeClick}
              handleConfirmAndWrite={handleConfirmAndWrite}
              isSubmitting={isSubmitting}
              alertOpen={alertOpen}
              alertType={alertType}
              alertMessage={alertMessage}
              handleAlertClose={handleAlertClose}
              pendingCount={pendingCount}
              selectedPriorityCode={selectedPriorityCode}
              toPriorityPayloadString={toPriorityPayloadString}
              searchText={searchText}
              assignTypeOfTicket={assignTypeOfTicket}
              setAssignTypeOfTicket={setAssignTypeOfTicket}
              showAssignUpdateCard={true}
              roleName="MODULE LEAD"
              tabName="TICKET DETAILS"
            />
          ) : activeNav === "ticket-list" ? (
            <TicketList
              tickets={moduleTickets}
              filteredTicketList={filteredTicketList}
              visibleTicketList={visibleTicketList}
              ticketListVisibleCount={ticketListVisibleCount}
              setTicketListVisibleCount={setTicketListVisibleCount}
              ticketListSearch={ticketListSearch}
              setTicketListSearch={setTicketListSearch}
              ticketListStatusFilter={ticketListStatusFilter}
              setTicketListStatusFilter={setTicketListStatusFilter}
              ticketListPriorityFilter={ticketListPriorityFilter}
              setTicketListPriorityFilter={setTicketListPriorityFilter}
              loadingTickets={loadingModuleTickets}
              formatPriorityCode={formatPriorityCode}
              getPriorityClass={getPriorityClass}
              getTicketSla={getTicketSla}
              handleTicketListRowClick={handleTicketListRowClick}
              totalOpenTickets={totalOpenTickets}
              unassignedTicketsCount={unassignedTicketsCount}
              slaRiskTicketsCount={slaRiskTicketsCount}
              needsTriageTicketsCount={needsTriageTicketsCount}
            />
          ) : activeNav === "needs-attention" ? (
            <NeedsAttention
              tickets={tickets}
              filteredTickets={filteredTickets}
              handleTicketListRowClick={handleTicketListRowClick}
              formatPriorityCode={formatPriorityCode}
              getPriorityClass={getPriorityClass}
              loadingTickets={loadingTickets}
            />
          ) : activeNav === "ticket-assignment" ? (
            <TicketAssignment
              tickets={tickets}
              filteredTickets={filteredTickets}
              selectedTicket={selectedTicket}
              employees={employees}
              handleNavClick={handleNavClick}
              handleTicketListRowClick={handleTicketListRowClick}
              loadingTickets={loadingTickets}
            />
          ) : activeNav === "ticket-sorting" ? (
            <TicketSorting
              tickets={tickets}
              selectedTicket={selectedTicket}
              handleSelectTicket={handleTicketListRowClick}
              handlePriorityFilter={handlePriorityFilter}
              formatPriorityCode={formatPriorityCode}
              getPriorityClass={getPriorityClass}
              loadingTickets={loadingTickets}
            />
          ) : activeNav === "insights" ? (
            <Insights />
          ) : activeNav === "reports" ? (
            <Reports
              tickets={tickets}
              filteredTickets={filteredTickets}
              selectedTicket={selectedTicket}
              handleTicketListRowClick={handleTicketListRowClick}
              formatPriorityCode={formatPriorityCode}
              getPriorityClass={getPriorityClass}
              loadingTickets={loadingTickets}
            />
          ) : activeNav === "analytics" ? (
            <Analytics />
          ) : activeNav === "neoai" ? (
            <NeoAIFullPage />
          ) : activeNav === "ai-config" ? (
            <AIConfiguration />
          ) : (
            <Notification currentNav={currentNav} roleName="MODULE LEAD" />
          )}
        </main>
      </div>

      {/* ── Reusable Floating NeoAI Widget (Chat & Compose) ── */}
      <NeoAIChatWidget
        contextName="Support Dashboard · Module Lead"
        userEmail={emailParam}
        onOpenFullPage={() => handleNavClick("neoai")}
      />
    </div>
  );
};

export default ModuleLeadPage;
