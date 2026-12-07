import React, { useState, useEffect, useRef } from 'react';
import { NeovaticMark } from "../Components/Common/NeovaticLogo";
import { useNavigate, useLocation } from "react-router-dom";
import "../Styles/ConsultantPage.css";
import { getUserInfo } from '../Utils/GetUserInfoHelper';
import { useTheme } from '../Context/ThemeContext';
import { getConsultantNotifications } from '../Utils/GetConsultantNotifications';
import { getModuleLeadNotifications } from '../Utils/GetModuleLeadNotifications';

// Helper to determine the console configuration and role based on current pathname
const getConsoleInfo = (pathname) => {
    const p = (pathname || "").toLowerCase();
    if (p.includes("consultant")) {
        return {
            title: "Consultant",
            role: "AMS CONSULTANT · SAP FICO",
            consoleTitle: "AMS Consultant console",
            scopeLabel: "Scope bound at sign-in: 4 customers · SAP FICO queue · Tier 0-1",
            path: "/consultant",
            scopeDesc: "Signed in through Entra ID with MFA. Scope: four customers, own queue, Tier 0-1 actions.",
        };
    }
    if (p.includes("modulelead")) {
        return {
            title: "Module Lead",
            role: "MODULE LEAD",
            consoleTitle: "Module Lead console",
            scopeLabel: "Scope bound at sign-in: 4 customers · all queues · Tier 0-2",
            path: "/moduleLead",
            scopeDesc: "Signed in through Entra ID with MFA. Scope: four customers, all queues, Tier 0-2 actions.",
        };
    }
    if (p.includes("executivesponser") || p.includes("executivesponsor")) {
        return {
            title: "Executive Sponsor",
            role: "EXECUTIVE SPONSOR",
            consoleTitle: "Executive Sponsor console",
            scopeLabel: "Portfolio read-only · no ticket content",
            path: "/ExecutiveSponser",
            scopeDesc: "Signed in through Entra ID with MFA. Scope: portfolio read-only, no ticket content.",
        };
    }
    if (p.includes("admin")) {
        return {
            title: "Platform Administrator",
            role: "PLATFORM ADMINISTRATOR",
            consoleTitle: "Platform Administrator console",
            scopeLabel: "Platform configuration · no customer data by default",
            path: "/administrator",
            scopeDesc: "Signed in through Entra ID with MFA. Scope: platform configuration and governance controls.",
        };
    }
    if (p.includes("slaframework") || p.includes("sla")) {
        return {
            title: "SLA Framework",
            role: "SLA FRAMEWORK",
            consoleTitle: "SLA Framework console",
            scopeLabel: "Framework owner · all customers · governance, KPIs and audit",
            path: "/SLAFramework",
            scopeDesc: "Signed in through Entra ID with MFA. Scope: framework owner, all customers, audit.",
        };
    }
    if (p.includes("customer")) {
        return {
            title: "Customer",
            role: "CUSTOMER",
            consoleTitle: "Customer console",
            scopeLabel: "Own tickets only · documents, timelines, UAT and sign-off",
            path: "/customer",
            scopeDesc: "Signed in through Entra ID with MFA. Scope: own tickets only, UAT and sign-off.",
        };
    }
    return {
        title: "Module Lead",
        role: "MODULE LEAD",
        consoleTitle: "Module Lead console",
        scopeLabel: "Scope bound at sign-in: 4 customers · all queues · Tier 0-2",
        path: "/moduleLead",
        scopeDesc: "Signed in through Entra ID with MFA. Scope: four customers, all queues, Tier 0-2 actions.",
    };
};

const formatDisplayName = (emailStr) => {
    if (!emailStr || typeof emailStr !== "string") return "User";
    const clean = emailStr.trim();
    if (clean.includes("@")) {
        const local = clean.split("@")[0];
        const parts = local.split(/[._-]/).filter(Boolean);
        if (parts.length > 1) {
            const first = parts[0].charAt(0).toUpperCase() + parts[0].slice(1);
            const last = parts[1].charAt(0).toUpperCase() + parts[1].slice(1);
            return `${first} ${last}`;
        } else if (parts.length === 1) {
            return parts[0].charAt(0).toUpperCase() + parts[0].slice(1);
        }
    }
    return clean.charAt(0).toUpperCase() + clean.slice(1);
};

const formatAvatarInitial = (emailStr) => {
    if (!emailStr || typeof emailStr !== "string") return "U";
    const clean = emailStr.trim();
    if (clean.includes("@")) {
        const local = clean.split("@")[0];
        const parts = local.split(/[._-]/).filter(Boolean);
        if (parts.length > 1) {
            return (parts[0].charAt(0) + parts[1].charAt(0)).toUpperCase();
        } else if (parts.length === 1) {
            return parts[0].charAt(0).toUpperCase();
        }
    }
    return clean.charAt(0).toUpperCase();
};

const TopBar = ({ setSearchText, searchText, onNotificationClick, isHome, onHomeClick }) => {
    const navigate = useNavigate();
    const location = useLocation();

    // Get the email from location state or localStorage
    const emailParam = location.state?.email || localStorage.getItem("userEmail") || "";

    // Derive display name, initial, module, and console metadata
    const displayName = formatDisplayName(emailParam);
    const userInitial = formatAvatarInitial(emailParam);
    const userModule = (localStorage.getItem("userModule") || localStorage.getItem("userClientName")).trim() || "Not Specified";
    const consoleInfo = getConsoleInfo(location.pathname);

    // Profile card open state, email copy state, and ref for outside click
    const [showProfile, setShowProfile] = useState(false);
    const [copiedEmail, setCopiedEmail] = useState(false);
    const [homeNotice, setHomeNotice] = useState(false);
    const profileRef = useRef(null);
    const searchInputRef = useRef(null);
    const homeNoticeTimerRef = useRef(null);

    useEffect(() => {
        return () => {
            if (homeNoticeTimerRef.current) clearTimeout(homeNoticeTimerRef.current);
        };
    }, []);

    // In-page navigation history scoped strictly to the current route (location.pathname)
    const routeHistoryRef = useRef({});
    const isHistoryNavRef = useRef(false);
    const [navState, setNavState] = useState({ canGoBack: false, canGoForward: false });

    useEffect(() => {
        const pathKey = (location.pathname || "/").toLowerCase();
        const currentUrl = `${location.pathname}${location.search || ""}`;
        const existing = routeHistoryRef.current[pathKey];

        if (isHistoryNavRef.current) {
            isHistoryNavRef.current = false;
            if (existing) {
                setNavState({
                    canGoBack: existing.index > 0,
                    canGoForward: existing.index < existing.entries.length - 1,
                });
                return;
            }
        }

        if (!existing) {
            routeHistoryRef.current[pathKey] = {
                entries: [{ url: currentUrl, search: location.search || "" }],
                index: 0,
            };
        } else {
            const currentEntry = existing.entries[existing.index];
            if (currentEntry?.url !== currentUrl) {
                if (existing.entries.length === 1 && existing.index === 0 && existing.entries[0].search === "") {
                    existing.entries[0] = { url: currentUrl, search: location.search || "" };
                } else {
                    const nextEntries = existing.entries.slice(0, existing.index + 1);
                    nextEntries.push({ url: currentUrl, search: location.search || "" });
                    existing.entries = nextEntries;
                    existing.index = nextEntries.length - 1;
                }
            }
        }

        const updated = routeHistoryRef.current[pathKey];
        setNavState({
            canGoBack: updated.index > 0,
            canGoForward: updated.index < updated.entries.length - 1,
        });
    }, [location.pathname, location.search]);

    const handleInPageBack = () => {
        const pathKey = (location.pathname || "/").toLowerCase();
        const history = routeHistoryRef.current[pathKey];
        if (!history || history.index <= 0) return;

        history.index -= 1;
        const target = history.entries[history.index];
        isHistoryNavRef.current = true;
        setNavState({
            canGoBack: history.index > 0,
            canGoForward: history.index < history.entries.length - 1,
        });
        navigate(target.url, { replace: true });
    };

    const handleInPageForward = () => {
        const pathKey = (location.pathname || "/").toLowerCase();
        const history = routeHistoryRef.current[pathKey];
        if (!history || history.index >= history.entries.length - 1) return;

        history.index += 1;
        const target = history.entries[history.index];
        isHistoryNavRef.current = true;
        setNavState({
            canGoBack: history.index > 0,
            canGoForward: history.index < history.entries.length - 1,
        });
        navigate(target.url, { replace: true });
    };

    useEffect(() => {
        const handleShortcut = (e) => {
            if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
                e.preventDefault();
                searchInputRef.current?.focus();
            }
        };
        document.addEventListener("keydown", handleShortcut);
        return () => document.removeEventListener("keydown", handleShortcut);
    }, []);

    const handleCopyEmail = async () => {
        if (!emailParam) return;
        try {
            await navigator.clipboard.writeText(emailParam);
            setCopiedEmail(true);
            setTimeout(() => setCopiedEmail(false), 1500);
        } catch {
            // Fallback ignored if clipboard permission is unavailable
        }
    };

    // Theme hook
    const { toggleTheme, isDark } = useTheme();

    // Role-specific unread notification count
    const [notifItems, setNotifItems] = useState([]);
    const [notifTick, setNotifTick] = useState(0);

    const pathLower = (location.pathname || "").toLowerCase();
    const isConsultantRoute = pathLower.includes("consultant");
    const isModuleLeadRoute = pathLower.includes("modulelead");

    useEffect(() => {
        if (!isConsultantRoute && !isModuleLeadRoute) {
            setNotifItems([]);
            return;
        }
        let cancelled = false;
        (async () => {
            try {
                const list = isModuleLeadRoute
                    ? await getModuleLeadNotifications()
                    : await getConsultantNotifications();
                if (!cancelled) {
                    setNotifItems(Array.isArray(list) ? list : []);
                }
            } catch {
                if (!cancelled) setNotifItems([]);
            }
        })();
        return () => {
            cancelled = true;
        };
    }, [isConsultantRoute, isModuleLeadRoute]);

    useEffect(() => {
        const handleNotifUpdate = () => setNotifTick((t) => t + 1);
        window.addEventListener("ams-notifications-updated", handleNotifUpdate);
        return () => window.removeEventListener("ams-notifications-updated", handleNotifUpdate);
    }, []);

    const unreadNotifCount = React.useMemo(() => {
        if ((!isConsultantRoute && !isModuleLeadRoute) || notifItems.length === 0) return 0;
        const resolvedRole = isModuleLeadRoute ? "MODULE LEAD" : "CONSULTANT";
        const email = (localStorage.getItem("userEmail") || "").trim().toLowerCase();
        const mod = (localStorage.getItem("userModule") || localStorage.getItem("module") || "").trim().toLowerCase();
        const userIdentity = isModuleLeadRoute ? mod || email || "default" : email || "default";

        let readList = [];
        let deletedList = [];
        try {
            readList = JSON.parse(localStorage.getItem(`ams_notif_read_${resolvedRole}_${userIdentity}`) || "[]");
            deletedList = JSON.parse(localStorage.getItem(`ams_notif_deleted_${resolvedRole}_${userIdentity}`) || "[]");
        } catch {
            readList = [];
            deletedList = [];
        }
        const readSet = new Set(Array.isArray(readList) ? readList : []);
        const deletedSet = new Set(Array.isArray(deletedList) ? deletedList : []);

        return notifItems.filter((item) => {
            const id = `${item?.ticketId || ""}_${item?.ticketStatus || ""}_${item?.reportedDate || ""}_${item?.assignedTo || ""}`;
            return !deletedSet.has(id) && !readSet.has(id);
        }).length;
    }, [notifItems, isConsultantRoute, isModuleLeadRoute, notifTick]);

    // Outside click & Escape key listeners for popover
    useEffect(() => {
        const handleClickOutside = (event) => {
            if (profileRef.current && !profileRef.current.contains(event.target)) {
                setShowProfile(false);
            }
        };
        const handleKeyDown = (event) => {
            if (event.key === "Escape") {
                setShowProfile(false);
            }
        };

        if (showProfile) {
            document.addEventListener("mousedown", handleClickOutside);
            document.addEventListener("keydown", handleKeyDown);
        }
        return () => {
            document.removeEventListener("mousedown", handleClickOutside);
            document.removeEventListener("keydown", handleKeyDown);
        };
    }, [showProfile]);

    const handleNotificationClick = () => {
        if (onNotificationClick) {
            onNotificationClick();
        } else {
            const currentParams = new URLSearchParams(location.search);
            currentParams.set("tab", "notifications");
            navigate(`?${currentParams.toString()}`);
        }
    };

    const handleSignOut = () => {
        localStorage.removeItem("token");
        localStorage.removeItem("tokenTime");
        localStorage.removeItem("userEmail");
        setShowProfile(false);
        navigate("/login", {
            state: {
                consoleTitle: consoleInfo.consoleTitle,
                scopeLabel: consoleInfo.scopeLabel,
                destinationPath: consoleInfo.path,
            },
            replace: true,
        });
    };

    const showAlreadyHomeMessage = () => {
        setHomeNotice(true);
        if (homeNoticeTimerRef.current) clearTimeout(homeNoticeTimerRef.current);
        homeNoticeTimerRef.current = setTimeout(() => {
            setHomeNotice(false);
        }, 2200);
    };

    const handleHomeClick = () => {
        const p = (location.pathname || "").toLowerCase();
        const tabParam = new URLSearchParams(location.search).get("tab");
        const fallbackIsHome =
            (p.includes("consultant") && (tabParam === "dashboard" || (!tabParam && localStorage.getItem("consultantActiveNav") === "dashboard"))) ||
            (p.includes("modulelead") && (tabParam === "dashboard" || (!tabParam && localStorage.getItem("moduleLeadActiveNav") === "dashboard")));

        const alreadyAtHome = typeof isHome === "boolean" ? isHome : fallbackIsHome;
        if (alreadyAtHome) {
            showAlreadyHomeMessage();
            return;
        }

        if (typeof onHomeClick === "function") {
            onHomeClick();
            return;
        }

        if (p.includes("consultant")) {
            localStorage.setItem("consultantActiveNav", "dashboard");
            navigate("/consultant?tab=dashboard");
            return;
        }
        if (p.includes("modulelead")) {
            localStorage.setItem("moduleLeadActiveNav", "dashboard");
            navigate("/moduleLead?tab=dashboard");
            return;
        }
        if (consoleInfo?.path) {
            navigate(consoleInfo.path);
            return;
        }
        navigate(localStorage.getItem("lastConsolePath") || "/");
    };

    return (
        <>
            {homeNotice && (
                <div className="mlp-topbar-home-toast" role="status" aria-live="polite">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <circle cx="12" cy="12" r="10" />
                        <line x1="12" y1="16" x2="12" y2="12" />
                        <line x1="12" y1="8" x2="12.01" y2="8" />
                    </svg>
                    <span>You are already on the home page</span>
                </div>
            )}
            <header className="mlp-topbar">
                {/* Left: Brand Logo & Navigation Pill */}
                <div className="mlp-topbar-left">
                    <div className="mlp-topbar-brand" onClick={handleHomeClick}>
                        <NeovaticMark size={26} className="mlp-brand-logo" />
                        <div className="mlp-brand-text">
                            <span className="mlp-brand-name">Neo AI Service Desk</span>
                            <span className="mlp-brand-tagline">UNDERSTOOD. GOVERNED. RESOLVED.</span>
                        </div>
                    </div>

                    <span className="mlp-topbar-divider" aria-hidden="true" />

                    <div className="mlp-topbar-nav-pill" role="group" aria-label="Page navigation">
                        <button
                            type="button"
                            className="mlp-topbar-nav-btn mlp-topbar-nav-home"
                            title="Home"
                            onClick={handleHomeClick}
                        >
                            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                                <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
                                <polyline points="9 22 9 12 15 12 15 22" />
                            </svg>
                        </button>

                        <span className="mlp-topbar-nav-sep" aria-hidden="true" />

                        <button
                            type="button"
                            className="mlp-topbar-nav-btn"
                            title="Back"
                            disabled={!navState.canGoBack}
                            onClick={handleInPageBack}
                        >
                            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                                <polyline points="15 18 9 12 15 6" />
                            </svg>
                        </button>

                        <button
                            type="button"
                            className="mlp-topbar-nav-btn"
                            title="Forward"
                            disabled={!navState.canGoForward}
                            onClick={handleInPageForward}
                        >
                            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                                <polyline points="9 18 15 12 9 6" />
                            </svg>
                        </button>
                    </div>
                </div>

                {/* Center: Search */}
                <div className="mlp-topbar-center">
                    <div className="mlp-search-box" onClick={() => searchInputRef.current?.focus()}>
                        <span className="mlp-search-icon">
                            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <circle cx="11" cy="11" r="8" />
                                <line x1="21" y1="21" x2="16.65" y2="16.65" />
                            </svg>
                        </span>
                        <input
                            ref={searchInputRef}
                            type="text"
                            className="mlp-search-input"
                            placeholder="Search tickets, customers, modules..."
                            value={searchText}
                            onChange={(e) => setSearchText(e.target.value)}
                        />
                        <kbd className="mlp-search-kbd" title="Press Ctrl+K or ⌘K to search">
                            ⌘K
                        </kbd>
                    </div>
                </div>

                {/* Right: Notifications & User Avatar with Profile Popover */}
                <div className="mlp-topbar-right" ref={profileRef}>
                    <button
                        type="button"
                        className="mlp-notif-icon-btn"
                        title="Notifications"
                        onClick={handleNotificationClick}
                    >
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
                            <path d="M13.73 21a2 2 0 0 1-3.46 0" />
                        </svg>
                        {unreadNotifCount > 0 && (
                            <span className="mlp-notif-count-badge">
                                {unreadNotifCount > 99 ? "99+" : unreadNotifCount}
                            </span>
                        )}
                    </button>
                    {/* Toggle Theme */}
                    {/* <button
                        type="button"
                        className="mlp-icon-btn"
                        title={isDark ? "Switch to Light Mode" : "Switch to Dark Mode"}
                        onClick={toggleTheme}
                    >
                        {isDark ? (
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                                <circle cx="12" cy="12" r="5" />
                                <line x1="12" y1="1" x2="12" y2="3" />
                                <line x1="12" y1="21" x2="12" y2="23" />
                                <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
                                <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
                                <line x1="1" y1="12" x2="3" y2="12" />
                                <line x1="21" y1="12" x2="23" y2="12" />
                                <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
                                <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
                            </svg>
                        ) : (
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                            </svg>
                        )}
                    </button> */}

                    {/* Avatar Badge & Profile Popover Card */}
                    <div className="mlp-avatar-wrapper">
                        <button
                            type="button"
                            className={`mlp-avatar-trigger ${showProfile ? "active" : ""}`}
                            title={displayName}
                            onClick={() => setShowProfile((prev) => !prev)}
                            aria-expanded={showProfile}
                        >
                            <span className="mlp-avatar-badge">{userInitial}</span>
                            <span className="mlp-avatar-name">{displayName}</span>
                            <svg
                                className={`mlp-avatar-chevron ${showProfile ? "open" : ""}`}
                                width="14"
                                height="14"
                                viewBox="0 0 24 24"
                                fill="none"
                                stroke="currentColor"
                                strokeWidth="2.2"
                                strokeLinecap="round"
                                strokeLinejoin="round"
                            >
                                <polyline points="6 9 12 15 18 9" />
                            </svg>
                        </button>

                        {/* Popover Card */}
                        {showProfile && (
                            <div className="mlp-profile-card" onClick={(e) => e.stopPropagation()}>
                                <div className="mlp-profile-header">
                                    <h4 className="mlp-profile-name">{displayName}</h4>
                                    <div className="mlp-profile-email-row">
                                        <span className="mlp-profile-email">{emailParam}</span>
                                        {emailParam && (
                                            <button
                                                type="button"
                                                className={`mlp-profile-copy-btn ${copiedEmail ? "copied" : ""}`}
                                                onClick={handleCopyEmail}
                                                title={copiedEmail ? "Copied!" : "Copy email"}
                                                aria-label={copiedEmail ? "Email copied" : "Copy email"}
                                            >
                                                {copiedEmail ? (
                                                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                                                        <polyline points="20 6 9 17 4 12" />
                                                    </svg>
                                                ) : (
                                                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                                                        <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
                                                        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
                                                    </svg>
                                                )}
                                            </button>
                                        )}
                                    </div>
                                </div>

                                <div className="mlp-profile-divider" />

                                <div className="mlp-profile-module-section">
                                    <span className="mlp-profile-module-label">ACTIVE MODULE</span>
                                    <div className="mlp-profile-module-card">
                                        <span className="mlp-profile-module-icon" aria-hidden="true">
                                            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                                <path d="M3 18v-6a9 9 0 0 1 18 0v6" />
                                                <path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z" />
                                            </svg>
                                        </span>
                                        <span className="mlp-profile-module-name">{userModule}</span>
                                    </div>
                                </div>

                                <div className="mlp-profile-divider" />

                                <div className="mlp-profile-footer">
                                    <button
                                        type="button"
                                        className="mlp-profile-signout-btn"
                                        onClick={handleSignOut}
                                    >
                                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                                            <polyline points="16 17 21 12 16 7" />
                                            <line x1="21" y1="12" x2="9" y2="12" />
                                        </svg>
                                        <span>Sign out</span>
                                    </button>
                                </div>
                            </div>
                        )}
                    </div>
                </div>
            </header>
        </>
    );
};

export default TopBar;