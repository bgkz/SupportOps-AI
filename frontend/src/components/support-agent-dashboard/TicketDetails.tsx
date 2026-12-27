import { useState } from "react";
import { ticketSchema, type Ticket } from "../../types/tickets";
import { errorText, post } from "../../utils/api";
import { reviewReason, statusLabel } from "../../utils/ticketLabels";
import "./TicketDetails.css";

type Props = { ticket: Ticket; onUpdated: (ticket: Ticket) => void };

export default function TicketDetails({ ticket, onUpdated }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const canDecide = ticket.status === "waiting_for_approval" && ticket.reply_draft !== null && ticket.approved === null;

  async function decide(approved: boolean) {
    if (busy || !canDecide) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const updated = ticketSchema.parse(await post(`/tickets/${ticket.id}/approval`, { approved }));
      onUpdated(updated);
      setMessage(approved ? "Entwurf freigegeben. Es wurde keine Nachricht versendet." : "Entwurf abgelehnt und Ticket als eskaliert markiert. Es wurde keine Nachricht versendet.");
    } catch (error) { setError(errorText(error)); }
    finally { setBusy(false); }
  }

  return (
    <div className="ticket-details">
      <h3>Ticket prüfen</h3>
      <p>Status: {statusLabel(ticket.status)}</p>
      <p>Prüfgrund: {reviewReason(ticket.review_reason)}</p>
      <p>Kategorie: {ticket.category ?? "Wird ermittelt"}</p>
      <p>Bestellung: {ticket.order_number ?? "Keine zugeordnet"}</p>
      <div className="customer-ticket-text"><h4>Kundenanfrage</h4><p>{ticket.text}</p></div>
      <div className="ai-generated-reply-draft">
        <h4>KI-Antwortentwurf</h4>
        <p>{typeof ticket.reply_draft?.reply_text === "string" ? ticket.reply_draft.reply_text : "Noch kein Entwurf vorhanden."}</p>
      </div>
      <h4>Wissensquellen</h4>
      {!ticket.knowledge_sources?.length && <p>Keine Quellen vorhanden.</p>}
      {ticket.knowledge_sources?.map((source, index) => (
        <details key={typeof source.id === "string" ? source.id : index}>
          <summary>{typeof source.source === "string" ? source.source : "Quelle"}</summary>
          <p style={{ whiteSpace: "pre-wrap" }}>{typeof source.text === "string" ? source.text : ""}</p>
        </details>
      ))}
      {!canDecide && ticket.approved === null && <p>Eine Entscheidung ist erst möglich, wenn ein prüfbarer Entwurf vorliegt.</p>}
      <div className="action-buttons">
        <button disabled={busy || !canDecide} onClick={() => { void decide(true); }}>Entwurf freigeben</button>
        <button disabled={busy || !canDecide} onClick={() => { void decide(false); }}>Ablehnen / eskalieren</button>
      </div>
      <p>Die Entscheidung wird gespeichert. Versand, Ersatzlieferungen und Erstattungen werden nicht ausgeführt.</p>
      {busy && <p role="status">Entscheidung wird gespeichert …</p>}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
