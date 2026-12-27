import { useState } from "react";
import type { User } from "../../types/user";
import "./SupportAgentDashboard.css";
import TicketList from "./TicketList";
import TicketDetails from "./TicketDetails";
import { useTickets } from "../../hooks/useTickets";

type Props = { user: User; onLogout: () => void };

export default function SupportAgentDashboard({ user, onLogout }: Props) {
  const { tickets, loading, error, refresh, updateTicket } = useTickets("/tickets/");
  const [showAll, setShowAll] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selectedTicket = tickets.find((ticket) => ticket.id === selectedId);
  const unresolved = tickets.filter((ticket) => !["resolved", "escalated", "failed"].includes(ticket.status));

  return (
    <div className="support-agent-dashboard">
      <h2>Support-Dashboard</h2>
      <p>{user.demo_workspace_id ? "Demo-Supportteam" : user.email}</p>
      <p>Entwürfe prüfen und Entscheidungen festhalten. Es werden keine Antworten versendet oder Shop-Aktionen ausgeführt.</p>
      <div className="ticket-queue">
        <h3>Tickets</h3>
        <div className="selector">
          <button aria-pressed={!showAll} onClick={() => setShowAll(false)}>Offen ({unresolved.length})</button>
          <button aria-pressed={showAll} onClick={() => setShowAll(true)}>Alle ({tickets.length})</button>
        </div>
        {loading && <p role="status">Tickets werden geladen …</p>}
        {!loading && tickets.length === 0 && <p>Noch keine Tickets. In der Kundenansicht eine Anfrage erstellen.</p>}
        <TicketList tickets={showAll ? tickets : unresolved} onSelect={(ticket) => setSelectedId(ticket.id)} />
      </div>
      {selectedTicket && (
        <div className="modal-overlay" onClick={() => setSelectedId(null)}>
          <div className="modal-content" role="dialog" aria-modal="true" aria-label="Ticketdetails" onClick={(event) => event.stopPropagation()}>
            <TicketDetails key={selectedTicket.id} ticket={selectedTicket} onUpdated={updateTicket} />
            <button onClick={() => setSelectedId(null)}>Schließen</button>
          </div>
        </div>
      )}
      <button onClick={refresh} disabled={loading}>Aktualisieren</button>
      <button onClick={onLogout}>Abmelden</button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
