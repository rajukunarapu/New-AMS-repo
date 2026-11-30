import React from "react";
import { useNeoAI } from "../../Context/NeoAIContext";

export default function DraftSimilarTickets({ message }) {
  const { askNeoAI, isThinking, activeTicketDraft } = useNeoAI();
  const run = (action, id) => askNeoAI(
    action === "search" ? "Find similar closed tickets" : action === "view" ? "View closed ticket" : action === "edit" ? "Edit draft" : "Continue creating ticket",
    null, action, id
  );
  if (!["ticket_preview", "draft_similar"].includes(message.actionType)) return null;
  return <section aria-label="Draft recommendations">
    {message.actionType === "draft_similar" && (message.data || []).map(ticket => (
      <article key={ticket.ticketNo} style={{ border: "1px solid currentColor", borderRadius: 10, padding: 12, marginBlock: 10 }}>
        <strong>{ticket.ticketNo}{ticket.title ? ` — ${ticket.title}` : ""}</strong>
        <p>{ticket.description || ticket.problem || "Description not recorded in AMS"}</p>
        <p>{ticket.ticketStatus || "Closed"}
          {Number.isFinite(ticket.similarity_score) && ` · Similarity score ${ticket.similarity_score.toFixed(3)}`}</p>
        <p>{ticket.solution_excerpt || ticket.resolution || "No consultant resolution recorded in AMS"}</p>
        <button type="button" disabled={isThinking || !activeTicketDraft} onClick={() => run("view", ticket.ticketNo)}>View complete ticket</button>
        {(ticket.solution_documents || []).map((document, index) => (
          <p key={index}><a href={document.url} target="_blank" rel="noopener noreferrer">View consultant document — {document.name}</a></p>
        ))}
      </article>
    ))}
    {activeTicketDraft && <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBlock: 10 }}>
      <button type="button" disabled={isThinking} onClick={() => run("search")}>{isThinking ? "Processing…" : message.error || message.actionType === "draft_similar" ? "Retry Similar Tickets" : "Find Similar Tickets"}</button>
      <button type="button" disabled={isThinking} onClick={() => run("continue")}>Continue Creating Ticket</button>
      <button type="button" disabled={isThinking} onClick={() => run("edit")}>Edit Draft</button>
      {message.actionType === "ticket_preview" && <button type="button" disabled={isThinking} onClick={() => askNeoAI("Submit")}>Create Ticket</button>}
      {message.actionType === "draft_similar" && <button type="button" disabled={isThinking} onClick={() => {
        if (window.confirm("Mark your issue resolved and discard this draft?")) run("resolved");
      }}>Issue Resolved</button>}
    </div>}
  </section>;
}
