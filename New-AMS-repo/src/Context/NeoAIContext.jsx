import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from "react";
import { sendAIChatQuery } from "../Services/AIChatService";
import { messagesForStorage } from "../Utils/neoAIMessageStorage";
 
export const DEFAULT_SUGGESTIONS = [
  "Which tickets are high priority?",
  "What is our SLA compliance this month?",
  "What are the most common issues reported?",
  "Can you summarize the last 5 tickets?",
];
 
export const KNOWLEDGE_RESPONSES = {};
 
const NeoAIContext = createContext();

const confirmationReplies = new Set([
  "yes", "yeah", "yep", "yes please", "yes, please", "yes go ahead",
  "yes, go ahead", "yes proceed", "yes, proceed", "sure", "go ahead",
  "proceed", "proceed please", "okay, proceed", "confirm", "submit",
  "submit it", "submit the ticket", "please submit", "please submit it",
  "create it", "create ticket", "create the ticket", "please create it",
  "looks good", "do it", "approved",
]);

const isDraftView = (message) => ["ticket_preview", "draft_similar"].includes(message.actionType);

export const NeoAIProvider = ({ children }) => {
  const [messages, setMessages] = useState(() => {
    try {
      const saved = localStorage.getItem("neoai_shared_messages");
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });
 
  const busyRef = useRef(false);
  const sessionRef = useRef(crypto.randomUUID());
  const [isThinking, setIsThinking] = useState(false);
  const [thinkingFlow, setThinkingFlow] = useState("search_tickets");
  const [activeTicketDraft, setActiveTicketDraft] = useState(null);
  const [draftMessageId, setDraftMessageId] = useState(() => messages.findLast(isDraftView)?.id ?? null);
  const [isCreatingTicket, setIsCreatingTicket] = useState(false);
  const [isReadingDraftScreenshot, setIsReadingDraftScreenshot] = useState(false);
  const draftReady = useRef(false);
  const draftStorageKey = localStorage.getItem("userEmail") || localStorage.getItem("email") || "current";
  useEffect(() => {
    const open = indexedDB.open("neoai-drafts", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("drafts");
    open.onsuccess = () => {
      const db = open.result;
      const get = db.transaction("drafts").objectStore("drafts").get(draftStorageKey);
      get.onsuccess = () => { setActiveTicketDraft(get.result || null); draftReady.current = true; db.close(); };
      get.onerror = () => { draftReady.current = true; db.close(); };
    };
    open.onerror = () => { draftReady.current = true; };
  }, [draftStorageKey]);
  useEffect(() => {
    if (!draftReady.current) return;
    const open = indexedDB.open("neoai-drafts", 1);
    open.onsuccess = () => {
      const db = open.result;
      const tx = db.transaction("drafts", "readwrite");
      if (activeTicketDraft) tx.objectStore("drafts").put(activeTicketDraft, draftStorageKey);
      else tx.objectStore("drafts").delete(draftStorageKey);
      tx.oncomplete = () => db.close();
    };
  }, [activeTicketDraft, draftStorageKey]);
  const [activeTrace, setActiveTrace] = useState({
    intent: "live Ticket LLM Intelligence",
    scope: "authenticated user + customer tenants",
    retrieval: "FastAPI + Gemini LLM engine",
    reranker: "ams_api query filter",
    minEvidence: "0.75",
    route: "Neovatic AMS API",
    writeActions: "routed via FastAPI backend",
    lastCall: "—",
  });
 
  // Helper to read file as Base64 Data URL preserving exact binary payload and filename
  const readFileAsDataUrl = (file) => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        let result = reader.result;
        if (result && typeof result === "string" && !result.includes(";name=")) {
          const parts = result.split(";base64,");
          if (parts.length === 2) {
            result = `${parts[0]};name=${encodeURIComponent(file.name)};base64,${parts[1]}`;
          }
        }
        resolve(result);
      };
      reader.onerror = (error) => reject(error);
      reader.onabort = (error) => reject(error);
      reader.readAsDataURL(file);
    });
  };

  const changeDraftScreenshot = async (file) => {
    if (busyRef.current || !activeTicketDraft) return false;
    busyRef.current = true;
    const sessionId = sessionRef.current;
    if (file) setIsReadingDraftScreenshot(true);
    try {
      if (file && !file.type.startsWith("image/")) return false;
      const screenshort = file ? await readFileAsDataUrl(file) : null;
      if ((file && !screenshort) || sessionRef.current !== sessionId) return false;
      const updated = {
        ...activeTicketDraft,
        screenshort,
        Screenshot: null,
        screenshot: null,
      };
      setActiveTicketDraft(updated);
      setMessages((previous) => previous.map((message) => (
        message.id === draftMessageId ? { ...message, ticketDraft: updated } : message
      )));
      return true;
    } catch {
      return false;
    } finally {
      if (sessionRef.current === sessionId) {
        busyRef.current = false;
        setIsReadingDraftScreenshot(false);
      }
    }
  };

  const updateDraftFields = useCallback((updates) => {
    if (!activeTicketDraft || !updates || typeof updates !== "object") return false;
    const updated = {
      ...activeTicketDraft,
      ...updates,
    };
    const hasClient = Boolean(String(updated.clientName || "").trim());
    const hasDesc = Boolean(String(updated.descriptionofTicket || "").trim());
    const pending = !hasClient ? "clientName" : !hasDesc ? "descriptionofTicket" : null;
    updated._pending_field = pending;
    updated._awaiting_confirmation = !pending;
    setActiveTicketDraft(updated);
    setMessages((previous) => previous.map((message) => (
      message.id === draftMessageId ? { ...message, ticketDraft: updated } : message
    )));
    return true;
  }, [activeTicketDraft, draftMessageId]);
 
  // Keep localStorage updated with chat turns (strip heavy screenshot data URLs to protect storage quota)
  useEffect(() => {
    try {
      const sanitized = messagesForStorage(messages.slice(-10), true);
      localStorage.setItem("neoai_shared_messages", JSON.stringify(sanitized));
    } catch (e) {
      console.error("Error persisting NeoAI messages", e);
    }
  }, [messages]);
 
  const askNeoAI = useCallback(async (questionText, attachedFile = null, draftAction = null, relatedTicketId = null) => {
    if (busyRef.current || !draftReady.current) return;
    busyRef.current = true;
    const sessionId = sessionRef.current;
    const userTypedText = (questionText || "").trim();
    const cleanUserText = userTypedText.replace(/^(?:\[\s*Attached\s+file:[^\]]*\]|Attached\s+file:[^\n]*)\s*/i, "").trim();
 
    let screenshotDataUrl = null;
    let attachedFileName = null;
    if (attachedFile) {
      try {
        attachedFileName = attachedFile.name;
        screenshotDataUrl = await readFileAsDataUrl(attachedFile);
      } catch (fileErr) {
        console.error("Error reading file attachment:", fileErr);
      }
    }
 
    if (sessionRef.current !== sessionId) return;
    const timeStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
 
    // 1. Add user message
    const userMsg = {
      id: Date.now(),
      sender: "user",
      query: cleanUserText || (attachedFileName ? `[Attached: ${attachedFileName}]` : ""),
      text: cleanUserText || (attachedFileName ? `[Attached: ${attachedFileName}]` : ""),
      attachedFileName: attachedFileName,
      screenshotUrl: screenshotDataUrl,
      time: timeStr,
    };
 
    setMessages((prev) => [...prev, userMsg]);
    const confirmation = cleanUserText.toLowerCase().replace(/[.!]+$/, "").trimEnd();
    const submittingDraft = Boolean(!draftAction && activeTicketDraft?._awaiting_confirmation && confirmationReplies.has(confirmation));
    const isGreeting = /^(hi|hello|hey|thanks|thank you|ok|okay|good morning|good afternoon|good evening|bye)[!.?]*$/i.test(cleanUserText);
    const isQueryPhrase = /\b(show|list|find|get|fetch|count|how many|summarize|summary|compare|last\s+\d+|top\s+\d+|which\s+tickets)\b/i.test(cleanUserText);
    const isCreateIntent = Boolean(attachedFile) || (
      !isQueryPhrase &&
      /\b(create|raise|log|open|report)\b.*\bticket\b|\b(error|dump|crash|not working|missing|failing|issue|bug)\b/i.test(cleanUserText)
    );
    const resolvedFlow = submittingDraft
      ? "submit_ticket"
      : (draftAction === "search" || /\bsimilar\b/i.test(cleanUserText))
        ? "similar_tickets"
        : isCreateIntent
          ? "create_draft"
          : isGreeting
            ? "greeting"
            : "search_tickets";
    setThinkingFlow(resolvedFlow);
    setIsThinking(true);
    setIsCreatingTicket(submittingDraft);
 
    try {
      const userEmailStored = localStorage.getItem("userEmail") || localStorage.getItem("email") || localStorage.getItem("neo_email");
      let username = userEmailStored || "user@neovatic.com";
      if (!userEmailStored) {
        const storedUser = localStorage.getItem("neo_user");
        if (storedUser) {
          try {
            const parsed = JSON.parse(storedUser);
            username = parsed.email || parsed.username || username;
          } catch { }
        }
      }
      const token = localStorage.getItem("token") || localStorage.getItem("jwt") || "";
 
      // Format conversation history for LLM context (strip heavy Base64 and cap length)
      const historyList = messages.slice(-4).map((m) => {
        let t = m.text || m.query || "";
        t = t.replace(/<img[^>]*src="data:image[^>]*>/gi, "[Image Attached]")
             .replace(/data:image\/[^;]+;base64,[A-Za-z0-9+/=]+/gi, "[Attached Image]");
        if (t.length > 250) t = t.slice(0, 250) + "...";
        return {
          sender: m.sender,
          text: t,
        };
      });
 
      const res = await sendAIChatQuery({
        username,
        sessionId,
        draftAction, relatedTicketId,
        message: cleanUserText || (screenshotDataUrl ? "[Screenshot Attached]" : ""),
        bearerToken: token,
        ticketDraft: activeTicketDraft,
        history: historyList,
        screenshort: screenshotDataUrl,
      });
 
      if (sessionRef.current !== sessionId) return;
      if (res.success && ["ticket_created", "ticket_cancelled"].includes(res.actionType)) {
        setActiveTicketDraft(null);
        setDraftMessageId(null);
      } else if (res.ticketDraft) {
        setActiveTicketDraft(res.ticketDraft);
      }
 
      const actionType = res.actionType || "query";
 
      const botMsg = {
        id: Date.now() + 1,
        sender: "bot",
        header: res.success ? "AI Assistant Response" : "Processing Notice",
        text: res.response,
        data: res.data || null,
        count: res.count || 0,
        actionType: actionType,
        ticketDraft: res.ticketDraft,
        error: res.error,
        tags: res.data && res.data.length > 0 ? [`Records: ${res.count}`, `Action: ${actionType}`] : ["LLM-Response"],
        telemetry: `FASTAPI AI ENGINE · ${res.count} MATCHES · TYPE: ${actionType.toUpperCase()}`,
        citation: "Cited from: Neovatic AMS Intelligence System",
        time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
 
      setMessages((prev) => [...prev, botMsg]);
      if (isDraftView(botMsg)) setDraftMessageId(botMsg.id);
      setActiveTrace((prev) => ({
        ...prev,
        intent: actionType,
        lastCall: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      }));
    } catch (err) {
      if (sessionRef.current !== sessionId) return;
      console.error("Error asking NeoAI:", err);
      const errorMsg = {
        id: Date.now() + 1,
        sender: "bot",
        header: "Connection Error",
        text: "Could not reach the AI Assistant backend. Please verify FastAPI service is running on http://localhost:8000.",
        citation: "System Exception",
        time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      if (sessionRef.current === sessionId) {
        busyRef.current = false;
        setIsThinking(false);
        setIsCreatingTicket(false);
      }
    }
  }, [messages, activeTicketDraft]);
 
  const resetChat = useCallback(() => {
    sessionRef.current = crypto.randomUUID();
    busyRef.current = false;
    setMessages([]);
    setActiveTicketDraft(null);
    setDraftMessageId(null);
    setIsCreatingTicket(false);
    setIsReadingDraftScreenshot(false);
    setIsThinking(false);
    try {
      localStorage.removeItem("neoai_shared_messages");
    } catch { }
  }, []);
 
  const loadConversation = useCallback((newMessages) => {
    sessionRef.current = crypto.randomUUID();
    busyRef.current = false;
    const list = Array.isArray(newMessages) ? newMessages : [];
    setMessages(list);
    setIsThinking(false);
    setDraftMessageId(null);
    setIsCreatingTicket(false);
    setIsReadingDraftScreenshot(false);
    try {
      localStorage.setItem("neoai_shared_messages", JSON.stringify(messagesForStorage(list)));
    } catch { }
  }, []);
 
  return (
    <NeoAIContext.Provider
      value={{
        messages,
        activeTicketDraft,
        draftMessageId,
        changeDraftScreenshot,
        updateDraftFields,
        isReadingDraftScreenshot,
        isCreatingTicket,
        isThinking,
        thinkingFlow,
        activeTrace,
        askNeoAI,
        resetChat,
        loadConversation,
        defaultSuggestions: DEFAULT_SUGGESTIONS,
      }}
    >
      {children}
    </NeoAIContext.Provider>
  );
};
 
export const useNeoAI = () => {
  const context = useContext(NeoAIContext);
  if (!context) {
    return {
      messages: [],
      isThinking: false,
      activeTrace: {},
      askNeoAI: () => { },
      resetChat: () => { },
      loadConversation: () => { },
      defaultSuggestions: DEFAULT_SUGGESTIONS,
    };
  }
  return context;
};
 
export default NeoAIContext;
