import { Button } from "@mui/material";
import SearchOutlined from "@mui/icons-material/SearchOutlined";
import { useNeoAI } from "../../Context/NeoAIContext";
import { SingleTicketCard } from "./FormattedMessage";
import "../../Styles/AMSTicketDraft.css";

export default function DraftSimilarTickets({ message }) {
  const { askNeoAI, isThinking, activeTicketDraft, draftMessageId } = useNeoAI();
  const active = Boolean(activeTicketDraft) && draftMessageId === message.id;
  const isDetailResponse = message.text === "Complete recorded ticket evidence.";
  const run = (action, id) => askNeoAI(
    action === "search" ? "Find similar tickets(Closed)" : action === "view" ? "View closed ticket" : action === "edit" ? "Edit draft" : "Continue creating ticket",
    null, action, id
  );
  if (!["ticket_preview", "draft_similar"].includes(message.actionType)) return null;
  if (message.actionType === "ticket_preview" && message.ticketDraft) return null;

  return (
    <section className="neoai-ams-draft" style={{ marginTop: 10 }} aria-label="Draft recommendations">
      {message.actionType === "draft_similar" && (message.data || []).map((ticket, idx) => {
        if (ticket._detail_view || isDetailResponse) {
          const cleanTicket = { ...ticket };
          delete cleanTicket.solution_documents;
          delete cleanTicket.similarity_score;
          delete cleanTicket.solution_excerpt;
          const docs = ticket.solution_documents || [];

          return (
            <div key={ticket.ticketNo || idx} style={{ marginBottom: 10 }}>
              <SingleTicketCard ticket={cleanTicket} />
              {docs.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 6 }}>
                  {docs.map((document, index) => (
                    <a
                      key={index}
                      href={document.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{ fontSize: "0.82rem", fontWeight: 600, color: "#047857" }}
                    >
                      View consultant document — {document.name}
                    </a>
                  ))}
                </div>
              )}
            </div>
          );
        }

        return (
          <article
            key={ticket.ticketNo || idx}
            style={{
              background: "#f8fafc",
              border: "1px solid #e2e8f0",
              borderRadius: 10,
              padding: "12px 14px",
              marginBottom: 10,
            }}
          >
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 6 }}>
              <strong style={{ fontSize: "0.95rem", color: "#0f172a" }}>
                {ticket.ticketNo}{ticket.title ? ` — ${ticket.title}` : ""}
              </strong>
              <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                <span className="neoai-draft-ready">{ticket.ticketStatus || "Closed"}</span>
                {Number.isFinite(ticket.similarity_score) && (
                  <span className="neoai-draft-priority-pill p3">
                    {Math.round(ticket.similarity_score * 100)}% match
                  </span>
                )}
              </div>
            </div>
            <p style={{ margin: "0 0 6px", fontSize: "0.86rem", color: "#0f172a" }}>
              {ticket.description || ticket.problem || "Description not recorded in AMS"}
            </p>
            <p style={{ margin: "0 0 10px", fontSize: "0.83rem", color: "#475569", background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 8, padding: "8px 10px" }}>
              <strong>Resolution: </strong>
              {ticket.solution_excerpt || ticket.resolution || "No consultant resolution recorded in AMS"}
            </p>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
              <Button
                size="small"
                variant="outlined"
                className="neoai-draft-btn-outline"
                disabled={isThinking || !activeTicketDraft}
                onClick={() => run("view", ticket.ticketNo)}
              >
                View complete ticket
              </Button>
              {(ticket.solution_documents || []).map((document, index) => (
                <a
                  key={index}
                  href={document.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  style={{ fontSize: "0.82rem", fontWeight: 600, color: "#047857" }}
                >
                  View consultant document — {document.name}
                </a>
              ))}
            </div>
          </article>
        );
      })}

      {active && (
        <footer className="neoai-draft-footer" style={{ borderTop: message.actionType === "draft_similar" ? "1px solid #e2e8f0" : "none", paddingTop: message.actionType === "draft_similar" ? 12 : 0, marginTop: message.actionType === "draft_similar" ? 12 : 0 }}>
          <div className="neoai-draft-footer-actions">
            <Button
              size="small"
              variant="outlined"
              className="neoai-draft-btn-outline"
              startIcon={<SearchOutlined fontSize="small" />}
              disabled={isThinking}
              onClick={() => run("search")}
            >
              {isThinking ? "Processing…" : message.error || message.actionType === "draft_similar" ? "Retry Similar Tickets" : "Find Similar Tickets"}
            </Button>
            <div className="neoai-draft-footer-right">
              <Button size="small" variant="outlined" className="neoai-draft-btn-outline" disabled={isThinking} onClick={() => run("edit")}>
                Edit Draft
              </Button>
              <Button size="small" variant="contained" className="neoai-draft-btn-primary" disabled={isThinking} onClick={() => run("continue")}>
                Continue Creating Ticket
              </Button>
              {message.actionType === "ticket_preview" && (
                <Button size="small" variant="contained" className="neoai-draft-btn-primary" disabled={isThinking} onClick={() => askNeoAI("Submit")}>
                  Create Ticket
                </Button>
              )}
              {message.actionType === "draft_similar" && (
                <Button
                  size="small"
                  variant="outlined"
                  className="neoai-draft-btn-danger"
                  disabled={isThinking}
                  onClick={() => {
                    if (window.confirm("Mark your issue resolved and discard this draft?")) run("resolved");
                  }}
                >
                  Issue Resolved
                </Button>
              )}
            </div>
          </div>
        </footer>
      )}
    </section>
  );
}
