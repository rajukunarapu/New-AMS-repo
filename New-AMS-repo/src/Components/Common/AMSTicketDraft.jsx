import { useRef, useState } from "react";
import { Button, Dialog, DialogContent, DialogTitle, LinearProgress } from "@mui/material";
import SearchOutlined from "@mui/icons-material/SearchOutlined";
import { useNeoAI } from "../../Context/NeoAIContext";
import FormattedMarkdown from "./FormattedMessage";
import "../../Styles/AMSTicketDraft.css";

const fields = [
  ["Client", "clientName"],
  ["AMS Instance", "ams"],
  ["Ticket Type", "typeofticket"],
  ["Priority", "priority"],
  ["Assigned Group", "assigntogroup"],
  ["Reported By", "reportedby"],
  ["Reported On", "reportedon"],
  ["Reported Time", "reportedontime"],
  ["Remarks", "remarks"],
];

const priorities = {
  "very high": { label: "P1 · Very High", tone: "p1" },
  high: { label: "P2 · High", tone: "p2" },
  medium: { label: "P3 · Medium", tone: "p3" },
  low: { label: "P4 · Low", tone: "p4" },
};

const previewHeading = "### AMS Ticket Creation Preview";

const formatDate = (value) => {
  const raw = String(value).split("T")[0];
  const parsed = new Date(`${raw}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
};

const displayValue = (key, value) => {
  if (!value) return key === "remarks" ? "None" : "—";
  if (key === "priority") return priorities[String(value).toLowerCase()]?.label || value;
  if (key === "reportedon") return formatDate(value);
  return value;
};

function screenshotDetails(draft) {
  const value = draft.screenshort || draft.Screenshot || draft.screenshot;
  if (typeof value !== "string" || /^(?:none|null|\*none\*|\*not provided\*)?$/i.test(value.trim())) return null;
  const data = value.trim().match(/^(data:image\/[\w.+-]+)(?:;name=([^;]+))?;base64,([\w+/=\s]+)$/i);
  if (data) {
    let name = data[2] || "Screenshot";
    try { name = decodeURIComponent(name); } catch { /* Keep the original filename. */ }
    return { name, src: data[1] + ";base64," + data[3].replace(/\s/g, "") };
  }
  if (/^https?:\/\//i.test(value.trim())) {
    try {
      const url = new URL(value.trim());
      return { name: url.pathname.split("/").pop() || "Screenshot", src: url.href };
    } catch { /* Keep unrecognized screenshot references as text. */ }
  }
  return { name: value };
}

export default function AMSTicketDraft({ message }) {
  const { activeTicketDraft, draftMessageId, askNeoAI, isThinking, isCreatingTicket,
    isReadingDraftScreenshot, changeDraftScreenshot } = useNeoAI();
  const [viewing, setViewing] = useState(false);
  const [failedFile, setFailedFile] = useState(null);
  const inputRef = useRef(null);

  const active = draftMessageId === message.id && Boolean(activeTicketDraft);
  const draft = active ? activeTicketDraft : message.ticketDraft;
  const ready = draft._awaiting_confirmation && !draft._pending_field;
  const attachment = screenshotDetails(draft);
  const previewIndex = message.text?.indexOf(previewHeading) ?? -1;
  const notice = previewIndex < 0 ? message.text : message.text.slice(0, previewIndex).trim().replace(/---$/, "");
  const editing = message.text?.endsWith("Tell me which fields to change.");
  const confidence = draft._typeofticket_confidence;
  const busy = isThinking || isReadingDraftScreenshot;

  const replace = async (file) => {
    if (file) setFailedFile(await changeDraftScreenshot(file) ? null : file);
  };

  return (
    <section className="neoai-ams-draft" aria-label="AMS Ticket Draft">
      <header className="neoai-draft-header">
        <h3>AMS Ticket Draft</h3>
        {active && ready && <span className="neoai-draft-ready">Ready to submit</span>}
      </header>
      <dl className="neoai-draft-description">
        <dt>Description</dt>
        <dd>{draft.descriptionofTicket || "Not provided"}</dd>
      </dl>
      {notice && <FormattedMarkdown text={notice} />}
      {draft._priority_adjustment_note && <p>{draft._priority_adjustment_note}</p>}
      {draft._clarification_question && <p>{draft._clarification_question}</p>}
      <dl className="neoai-draft-details">
        {fields.map(([label, key]) => {
          const priorityTone = key === "priority" ? priorities[String(draft[key] || "").toLowerCase()]?.tone : null;
          return (
            <div key={key} className="neoai-draft-field-row">
              <dt>{label}</dt>
              <div className="neoai-draft-field-value">
                <dd>
                  {priorityTone ? (
                    <span className={`neoai-draft-priority-pill ${priorityTone}`}>
                      {displayValue(key, draft[key])}
                    </span>
                  ) : (
                    displayValue(key, draft[key])
                  )}
                </dd>
                {key === "typeofticket" && Number.isFinite(confidence) && (
                  <dd className="neoai-draft-note">Auto-classified · {Math.trunc(confidence * 100)}%</dd>
                )}
                {key === "assigntogroup" && draft[key] && draft._assigntogroup_source === "auto" && (
                  <dd className="neoai-draft-note">Auto-routed</dd>
                )}
              </div>
            </div>
          );
        })}
      </dl>
      {active && draft._pending_field && (
        <p>Please provide {fields.find(([, key]) => key === draft._pending_field)?.[0] || "the description"} in chat.</p>
      )}
      {active && editing && <p>Tell me which fields to change in chat.</p>}
      <section className="neoai-draft-screenshot" aria-label="Screenshot">
        <h4>Screenshot</h4>
        <div className="neoai-draft-attachment-box">
          {attachment ? (
            <div className="neoai-draft-attachment">
              {attachment.src && <img src={attachment.src} alt="" />}
              <span>{attachment.name}</span>
            </div>
          ) : (
            <p className="neoai-draft-note">No attachment</p>
          )}
          {(attachment?.src || active) && (
            <div className="neoai-draft-attachment-actions">
              {attachment?.src && (
                <Button size="small" variant="outlined" className="neoai-draft-btn-outline" onClick={() => setViewing(true)}>
                  View
                </Button>
              )}
              {active && (
                <>
                  <input ref={inputRef} type="file" accept="image/*" hidden onChange={(event) => {
                    const file = event.target.files[0];
                    event.target.value = "";
                    replace(file);
                  }} />
                  <Button size="small" variant="outlined" className="neoai-draft-btn-outline" disabled={busy} onClick={() => inputRef.current.click()}>
                    {attachment ? "Replace" : "Attach Screenshot"}
                  </Button>
                  {attachment && (
                    <Button size="small" variant="outlined" className="neoai-draft-btn-danger" disabled={busy} onClick={() => changeDraftScreenshot(null)}>
                      Remove
                    </Button>
                  )}
                </>
              )}
            </div>
          )}
        </div>
        {active && isReadingDraftScreenshot && <LinearProgress aria-label="Reading screenshot" />}
        {active && failedFile && (
          <div role="alert">
            <p>Could not read {failedFile.name}. Choose a screenshot or retry.</p>
            <Button size="small" disabled={busy} onClick={() => replace(failedFile)}>Retry</Button>
            <Button size="small" disabled={busy} onClick={() => setFailedFile(null)}>Remove failed selection</Button>
          </div>
        )}
      </section>
      {active && (
        <footer className="neoai-draft-footer">
          <div className="neoai-draft-footer-actions">
            <Button
              size="small"
              variant="outlined"
              className="neoai-draft-btn-outline"
              startIcon={<SearchOutlined fontSize="small" />}
              disabled={busy}
              onClick={() => askNeoAI("Find similar closed tickets", null, "search")}
            >
              Find Similar Tickets
            </Button>
            <div className="neoai-draft-footer-right">
              <Button
                size="small"
                variant="outlined"
                className="neoai-draft-btn-outline"
                disabled={busy}
                onClick={() => askNeoAI("Edit draft", null, "edit")}
              >
                Edit Draft
              </Button>
              <Button
                size="small"
                variant="contained"
                className="neoai-draft-btn-primary"
                disabled={busy || !ready}
                onClick={() => askNeoAI("Submit")}
              >
                {isCreatingTicket ? "Creating Ticket…" : "Create Ticket"}
              </Button>
            </div>
          </div>
          {ready && (
            <p className="neoai-draft-helper">
              Reply <strong>Submit</strong> to create the ticket or <strong>Cancel</strong> to discard it.
            </p>
          )}
        </footer>
      )}
      {attachment?.src && (
        <Dialog open={viewing} onClose={() => setViewing(false)} fullWidth maxWidth="lg" aria-label="Screenshot preview">
          <DialogTitle>{attachment.name}</DialogTitle>
          <DialogContent>
            <img className="neoai-draft-full-image" src={attachment.src} alt={attachment.name} />
            <Button onClick={() => setViewing(false)}>Close</Button>
          </DialogContent>
        </Dialog>
      )}
    </section>
  );
}

export function DraftMessage({ message }) {
  if (message.actionType !== "ticket_preview" || !message.ticketDraft) {
    return <FormattedMarkdown text={message.text || message.header} />;
  }
  return <AMSTicketDraft message={message} />;
}
