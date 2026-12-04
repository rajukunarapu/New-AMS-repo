import { useRef, useState } from "react";
import { Button, Dialog, DialogContent, DialogTitle, LinearProgress } from "@mui/material";
import SearchOutlined from "@mui/icons-material/SearchOutlined";
import { useNeoAI } from "../../Context/NeoAIContext";
import { routeModule } from "../../Services/AIChatService";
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

const TICKET_TYPES = ["Incident", "Change Request", "Service request", "S PO"];

const ALLOWED_PRIORITIES_BY_TYPE = {
  Incident: ["Very High", "High", "Medium"],
  "Change Request": ["Low"],
  "Service request": ["High", "Medium", "Low"],
  "S PO": ["High", "Medium", "Low"],
};

const DEFAULT_PRIORITY_BY_TYPE = {
  Incident: "Medium",
  "Change Request": "Low",
  "Service request": "Low",
  "S PO": "Low",
};

const MASTER_CLIENTS = [
  "AAB",
  "ACSEN HyVeg Pvt Ltd",
  "AJAX Engineering Pvt Ltd",
  "Ananth Technologies Pvt Ltd",
  "Associated Broadcasting Company Pvt. Ltd _ TV 9",
  "ATG",
  "Avaada Energy Private Limited",
  "Avon Cycles Limited",
  "Bajaj Sons",
  "BALAJI AMINES LIMITED",
  "Bharathi Cement",
  "BirlaNU",
  "Casagrand Builder Private Limited",
  "Ceylon Petroleum Storage Terminals Limited",
  "Chambal Fertilisers and Chemicals Ltd.",
  "CLOUD4C",
  "Deevyashakti India Private Limited",
  "Dhampur Bio Organics",
  "DIMO Lanka",
  "Dixon",
  "E. B. CREASY & CO., PLC",
  "Electrosteel Castings Limited",
  "Eros International Media Ltd",
  "ETG World",
  "Ginni International Ltd",
  "GNA Gears Limited",
  "GRANULES INDIA LIMITED",
  "GVK BIO",
  "Heritage",
  "HFCL LTD",
  "Himedia Laboratories Pvt Ltd",
  "ICPL-Indus Coffee",
  "IndoEnviro",
  "Integrated Cleanroom Technologies Private Limited",
  "Jindal Steel & Power Ltd",
  "JK Agri Genetics Ltd",
  "Kaleesuwari Refinery Private limited",
  "Karamtara Engineering Pvt Ltd",
  "KIMS",
  "Lanco anpara power limited",
  "Lankem Ceylon PLC",
  "Lloyds Metals",
  "Luxor Writing Instruments Pvt Ltd",
  "Mahyco",
  "MDG-MedGenome Labs",
  "Medreich Ltd",
  "MEGHALAYA CEMENTS LTD",
  "MERLINHAWK AEROSPACE PVT.LTD",
  "Midwest Granite Pvt Ltd",
  "MYK LATICRETE",
  "Navabharat Limited",
  "NEULAND LABS",
  "NTF India Pvt. Ltd.",
  "Organic India Pvt Ltd",
  "ORIENT CEMENT LIMITED",
  "Patil rail infrastructure private limited",
  "Phone Pe",
  "Pitti Engineering Limited",
  "PIX Transmissions Limited",
  "Premier Energies Limited",
  "Priya Foods Ltd",
  "Puzzolana Machinery Fabricators LLP",
  "Ramky Enviro Engineers Limited",
  "RE Sustainability limited",
  "Rockman",
  "Sangkaj Group",
  "SAURASHTRA CEMENT LIMITED",
  "SeedWorks International Pvt Ltd",
  "Shree Renuka Sugars Ltd",
  "SUDHAKAR PIPES AND FITTINGS",
  "SUPREME NONWOVEN INDUSTRIES PVT LTD",
  "THRIVENI EARTH MOVERS PVT LTD",
  "Tilak Nagar Industries",
  "UML",
  "Vectus Industries Limited",
  "Vista Furnishing Limited",
  "VPL-Vectus Polymers Pvt Ltd",
  "WAVE INFRA",
  "Wavin",
];

const priorities = {
  "very high": { label: "P1 · Very High", tone: "p1", canonical: "Very High" },
  high: { label: "P2 · High", tone: "p2", canonical: "High" },
  medium: { label: "P3 · Medium", tone: "p3", canonical: "Medium" },
  low: { label: "P4 · Low", tone: "p4", canonical: "Low" },
};

const previewHeading = "### AMS Ticket Creation Preview";

const normalizePriority = (value) => priorities[String(value || "").trim().toLowerCase()]?.canonical || "Medium";

const normalizeTicketType = (value) => {
  const clean = String(value || "").trim().toLowerCase();
  if (clean === "change request") return "Change Request";
  if (clean === "service request") return "Service request";
  if (clean === "s po") return "S PO";
  return "Incident";
};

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
  const {
    activeTicketDraft, draftMessageId, askNeoAI, isThinking, isCreatingTicket,
    isReadingDraftScreenshot, changeDraftScreenshot, updateDraftFields,
  } = useNeoAI();
  const [viewing, setViewing] = useState(false);
  const [failedFile, setFailedFile] = useState(null);
  const [isEditing, setIsEditing] = useState(false);
  const [isSavingEdits, setIsSavingEdits] = useState(false);
  const [editForm, setEditForm] = useState({});
  const inputRef = useRef(null);

  const active = draftMessageId === message.id && Boolean(activeTicketDraft);
  const draft = active ? activeTicketDraft : message.ticketDraft;
  const ready = draft._awaiting_confirmation && !draft._pending_field;
  const attachment = screenshotDetails(draft);
  const previewIndex = message.text?.indexOf(previewHeading) ?? -1;
  const notice = previewIndex < 0 ? message.text : message.text.slice(0, previewIndex).trim().replace(/---$/, "");
  const editingPrompt = message.text?.endsWith("Tell me which fields to change.");
  const confidence = draft._typeofticket_confidence;
  const busy = isThinking || isReadingDraftScreenshot || isSavingEdits;

  const userEmail = (localStorage.getItem("userEmail") || localStorage.getItem("email") || draft.reportedby || "").trim().toLowerCase();
  const isInternalUser = userEmail.endsWith("@neovatic.com") || ["sla@admin.com", "admin@admin.com"].includes(userEmail);

  const replace = async (file) => {
    if (file) setFailedFile(await changeDraftScreenshot(file) ? null : file);
  };

  const startEditing = () => {
    const type = normalizeTicketType(draft.typeofticket);
    const allowedPrios = ALLOWED_PRIORITIES_BY_TYPE[type] || ["Medium"];
    const currentPrio = normalizePriority(draft.priority);
    setEditForm({
      descriptionofTicket: draft.descriptionofTicket || "",
      clientName: draft.clientName || "",
      typeofticket: type,
      priority: allowedPrios.includes(currentPrio) ? currentPrio : DEFAULT_PRIORITY_BY_TYPE[type],
      remarks: draft.remarks || "",
    });
    setIsEditing(true);
  };

  const handleTypeChange = (nextType) => {
    const allowed = ALLOWED_PRIORITIES_BY_TYPE[nextType] || ["Medium"];
    const nextPriority = allowed.includes(editForm.priority) ? editForm.priority : DEFAULT_PRIORITY_BY_TYPE[nextType];
    setEditForm((prev) => ({
      ...prev,
      typeofticket: nextType,
      priority: nextPriority,
    }));
  };

  const saveEdits = async () => {
    if (!updateDraftFields) return;
    const nextDesc = editForm.descriptionofTicket.trim();
    const descChanged = nextDesc !== String(draft.descriptionofTicket || "").trim();
    const typeChanged = editForm.typeofticket !== normalizeTicketType(draft.typeofticket);

    const updates = {
      descriptionofTicket: nextDesc,
      typeofticket: editForm.typeofticket,
      priority: editForm.priority,
      remarks: editForm.remarks.trim(),
      _priority_adjustment_note: null,
      _clarification_question: null,
    };
    if (isInternalUser && editForm.clientName) {
      updates.clientName = editForm.clientName;
    }
    if (editForm.priority !== normalizePriority(draft.priority)) {
      updates._user_explicit_priority = editForm.priority;
      updates._priority_source = "manual";
    }
    if (typeChanged) {
      updates._typeofticket_source = "manual";
      updates._typeofticket_confidence = null;
    } else if (descChanged && draft.typeofticket) {
      updates._typeofticket_source = "manual";
    }

    if (descChanged && draft._assigntogroup_source !== "manual" && nextDesc) {
      setIsSavingEdits(true);
      try {
        const routed = await routeModule(nextDesc);
        if (routed?.assigned_group) {
          updates.assigntogroup = routed.assigned_group;
          updates._assigntogroup_source = "auto";
          updates._routed_description = nextDesc;
        }
      } finally {
        setIsSavingEdits(false);
      }
    }

    updateDraftFields(updates);
    setIsEditing(false);
  };

  const activeType = isEditing ? editForm.typeofticket : normalizeTicketType(draft.typeofticket);
  const allowedPriorities = ALLOWED_PRIORITIES_BY_TYPE[activeType] || ["Very High", "High", "Medium", "Low"];
  const clientOptions = draft.clientName && !MASTER_CLIENTS.includes(draft.clientName)
    ? [draft.clientName, ...MASTER_CLIENTS]
    : MASTER_CLIENTS;

  return (
    <section className="neoai-ams-draft" aria-label="AMS Ticket Draft">
      <header className="neoai-draft-header">
        <h3>AMS Ticket Draft</h3>
        {active && isEditing && <span className="neoai-draft-editing-pill">Editing</span>}
        {active && ready && !isEditing && <span className="neoai-draft-ready">Ready to submit</span>}
      </header>

      <dl className="neoai-draft-description">
        <dt>Description</dt>
        <dd>
          {active && isEditing ? (
            <textarea
              className="neoai-draft-textarea"
              rows={2}
              value={editForm.descriptionofTicket}
              onChange={(e) => setEditForm((prev) => ({ ...prev, descriptionofTicket: e.target.value }))}
              placeholder="Describe the issue..."
            />
          ) : (
            draft.descriptionofTicket || "Not provided"
          )}
        </dd>
      </dl>

      {notice && !isEditing && <FormattedMarkdown text={notice} />}
      {draft._priority_adjustment_note && !isEditing && <p>{draft._priority_adjustment_note}</p>}
      {draft._clarification_question && !isEditing && <p>{draft._clarification_question}</p>}

      <dl className="neoai-draft-details">
        {fields.map(([label, key]) => {
          const priorityTone = key === "priority" ? priorities[String(draft[key] || "").toLowerCase()]?.tone : null;
          const canEditField = active && isEditing && (
            key === "typeofticket" ||
            key === "priority" ||
            key === "remarks" ||
            (key === "clientName" && isInternalUser)
          );

          return (
            <div key={key} className="neoai-draft-field-row">
              <dt>{label}</dt>
              <div className="neoai-draft-field-value">
                <dd>
                  {canEditField ? (
                    key === "clientName" ? (
                      <select
                        className="neoai-draft-select"
                        aria-label="Client"
                        value={editForm.clientName}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, clientName: e.target.value }))}
                      >
                        <option value="">Select client</option>
                        {clientOptions.map((client) => (
                          <option key={client} value={client}>{client}</option>
                        ))}
                      </select>
                    ) : key === "typeofticket" ? (
                      <select
                        className="neoai-draft-select"
                        aria-label="Ticket Type"
                        value={editForm.typeofticket}
                        onChange={(e) => handleTypeChange(e.target.value)}
                      >
                        {TICKET_TYPES.map((type) => (
                          <option key={type} value={type}>{type}</option>
                        ))}
                      </select>
                    ) : key === "priority" ? (
                      <select
                        className="neoai-draft-select"
                        aria-label="Priority"
                        value={editForm.priority}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, priority: e.target.value }))}
                      >
                        {allowedPriorities.map((prio) => (
                          <option key={prio} value={prio}>
                            {priorities[prio.toLowerCase()]?.label || prio}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        type="text"
                        className="neoai-draft-input"
                        aria-label="Remarks"
                        value={editForm.remarks}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, remarks: e.target.value }))}
                        placeholder="Optional remarks"
                      />
                    )
                  ) : priorityTone ? (
                    <span className={`neoai-draft-priority-pill ${priorityTone}`}>
                      {displayValue(key, draft[key])}
                    </span>
                  ) : key === "assigntogroup" && !draft[key] && draft.descriptionofTicket ? (
                    <span className="neoai-draft-note">Auto-routing on submit</span>
                  ) : (
                    displayValue(key, draft[key])
                  )}
                </dd>
                {!isEditing && key === "typeofticket" && Number.isFinite(confidence) && (
                  <dd className="neoai-draft-note">Auto-classified · {Math.trunc(confidence * 100)}%</dd>
                )}
                {key === "assigntogroup" && draft[key] && draft._assigntogroup_source === "auto" && (
                  <dd className="neoai-draft-note">Auto-routed</dd>
                )}
                {isEditing && key === "priority" && (
                  <dd className="neoai-draft-note">Allowed for {activeType}</dd>
                )}
              </div>
            </div>
          );
        })}
      </dl>

      {active && !isEditing && draft._pending_field && (
        <p>Please provide {fields.find(([, key]) => key === draft._pending_field)?.[0] || "the description"} in chat.</p>
      )}
      {active && !isEditing && editingPrompt && <p>Tell me which fields to change in chat.</p>}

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
            {!isEditing ? (
              <Button
                size="small"
                variant="outlined"
                className="neoai-draft-btn-outline"
                startIcon={<SearchOutlined fontSize="small" />}
                disabled={busy}
                onClick={() => askNeoAI("Find similar tickets(Closed)", null, "search")}
              >
                Find Similar Tickets
              </Button>
            ) : (
              <span className="neoai-draft-note">Edit fields above, then save changes.</span>
            )}
            <div className="neoai-draft-footer-right">
              {isEditing ? (
                <>
                  <Button
                    size="small"
                    variant="outlined"
                    className="neoai-draft-btn-danger"
                    disabled={busy}
                    onClick={() => setIsEditing(false)}
                  >
                    Cancel
                  </Button>
                  <Button
                    size="small"
                    variant="contained"
                    className="neoai-draft-btn-primary"
                    disabled={busy || !editForm.descriptionofTicket?.trim()}
                    onClick={saveEdits}
                  >
                    {isSavingEdits ? "Saving…" : "Save Changes"}
                  </Button>
                </>
              ) : (
                <>
                  <Button
                    size="small"
                    variant="outlined"
                    className="neoai-draft-btn-danger"
                    disabled={busy}
                    onClick={() => askNeoAI("Cancel")}
                  >
                    Cancel
                  </Button>
                  <Button
                    size="small"
                    variant="outlined"
                    className="neoai-draft-btn-outline"
                    disabled={busy}
                    onClick={startEditing}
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
                </>
              )}
            </div>
          </div>
          {ready && !isEditing && (
            <p className="neoai-draft-helper">
              Reply <strong>Submit</strong> to create the ticket or <strong>Cancel</strong> to discard it.
            </p>
          )}
        </footer>
      )}

      {attachment?.src && (
        <Dialog open={viewing} onClose={() => setViewing(false)} fullWidth maxWidth="lg" aria-label="Screenshot preview">
          <DialogTitle
            sx={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 1.5,
              borderBottom: "1px solid #e2e8f0",
              py: 1.5,
              px: 2.5,
            }}
          >
            <span style={{ fontSize: "1rem", fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {attachment.name}
            </span>
            <button
              type="button"
              className="neoai-draft-preview-close-btn"
              onClick={() => setViewing(false)}
              aria-label="Close screenshot preview"
              title="Close"
            >
              ✕
            </button>
          </DialogTitle>
          <DialogContent sx={{ pt: 2, pb: 2.5 }}>
            <img className="neoai-draft-full-image" src={attachment.src} alt={attachment.name} />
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
