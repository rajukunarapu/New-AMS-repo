import { useEffect, useState } from "react";
import { CircularProgress } from "@mui/material";
import CheckIcon from "@mui/icons-material/Check";
import "../../Styles/ThinkingStepper.css";

const FLOW_STEPS = {
  create_draft: [
    { label: "Review request", detail: "Reading your issue description and attachments..." },
    { label: "Analyze ticket details", detail: "Identifying the client, issue, ticket type, and priority..." },
    { label: "Prepare draft", detail: "Auto-routing assignment group and building draft preview..." },
    { label: "Ready for review", detail: "Draft ready for review." },
  ],
  similar_tickets: [
    { label: "Read draft", detail: "Reading the current ticket details..." },
    { label: "Retrieve related tickets", detail: "Using semantic search to find tickets with similar issues..." },
    { label: "Rank by relevance", detail: "Comparing past resolutions and relevance..." },
    { label: "Matches ready", detail: "Similar tickets ready." },
  ],
  search_tickets: [
    { label: "Read search request", detail: "Understanding your filters and query..." },
    { label: "Look up tickets", detail: "Searching AMS for matching tickets..." },
    { label: "Prepare results", detail: "Summarizing findings and formatting records..." },
    { label: "Search complete", detail: "Search complete." },
  ],
  submit_ticket: [
    { label: "Validate draft", detail: "Checking required fields and priority policy..." },
    { label: "Finalize payload", detail: "Preparing ticket details and attachments for AMS..." },
    { label: "Create in AMS", detail: "Submitting ticket to AMS..." },
    { label: "Ticket created", detail: "Ticket created in AMS." },
  ],
};

export default function ThinkingStepper({ flow = "search_tickets", compact = false }) {
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    if (flow === "greeting") return undefined;

    const t1 = setTimeout(() => setActiveIndex(1), 450);
    const t2 = setTimeout(() => setActiveIndex(2), 1800);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [flow]);

  if (flow === "greeting") {
    return (
      <div className="neoai-stepper-greeting">
        <CircularProgress size={14} color="inherit" thickness={5} />
        <span>Preparing response...</span>
      </div>
    );
  }

  const steps = FLOW_STEPS[flow] || FLOW_STEPS.search_tickets;
  const activeStep = steps[activeIndex] || steps[0];

  return (
    <div className={`neoai-thinking-stepper${compact ? " compact" : ""}`} role="status" aria-live="polite">
      <div className="neoai-stepper-track">
        {steps.map((step, idx) => {
          const isDone = idx < activeIndex;
          const isActive = idx === activeIndex;
          return (
            <div key={step.label} className="neoai-stepper-item">
              <div className="neoai-stepper-node-row">
                {idx > 0 && (
                  <span className={`neoai-stepper-line${idx <= activeIndex ? " active" : ""}`} />
                )}
                <span
                  className={`neoai-stepper-circle${isDone ? " done" : isActive ? " active" : ""}`}
                >
                  {isDone ? <CheckIcon sx={{ fontSize: compact ? 13 : 15 }} /> : idx + 1}
                </span>
                {idx < steps.length - 1 && (
                  <span className={`neoai-stepper-line${idx < activeIndex ? " active" : ""}`} />
                )}
              </div>
              <span className={`neoai-stepper-label${isDone ? " done" : isActive ? " active" : ""}`}>
                {step.label}
              </span>
            </div>
          );
        })}
      </div>
      <p className="neoai-stepper-detail">{activeStep.detail}</p>
    </div>
  );
}
