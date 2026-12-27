import type { Ticket } from "../../types/tickets";
import { reviewReason, statusLabel } from "../../utils/ticketLabels";

type Props = { ticket: Ticket };

export default function TicketProgress({ ticket }: Props) {
  const processing = ticket.status === "pending" || ticket.status === "processing";
  return (
    <div className="ticket-progress-container" role="status" aria-live="polite">
      <strong>{statusLabel(ticket.status)}</strong>
      {processing ? <p>Bestellung und Wissensquellen werden geprüft. Der Status aktualisiert sich automatisch.</p>
        : <p>{reviewReason(ticket.review_reason)}</p>}
      {ticket.status === "waiting_for_approval" && <p>Das Supportteam prüft die Anfrage. Ein Antwortentwurf liegt nur vor, wenn passende Informationen verfügbar waren.</p>}
      {ticket.status === "resolved" && <p>Die Freigabe wurde gespeichert. Diese Demo versendet keine Nachrichten.</p>}
    </div>
  );
}
