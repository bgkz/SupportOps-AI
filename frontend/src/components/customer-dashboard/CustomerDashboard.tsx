import { useEffect, useState } from "react";
import type { User } from "../../types/user";
import { orderSchema, type Order } from "../../types/order";
import { ticketSchema } from "../../types/tickets";
import { useTickets } from "../../hooks/useTickets";
import { api, errorText } from "../../utils/api";
import { statusLabel } from "../../utils/ticketLabels";
import TicketProgress from "./TicketProgress";
import "./CustomerDashboard.css";
import "./TicketProgress.css";

type Props = { user: User; onLogout: () => void };

export default function CustomerDashboard({ user, onLogout }: Props) {
  const { tickets, loading, error: ticketError, refresh } = useTickets(`/tickets/user/${user.id}`);
  const [orders, setOrders] = useState<Order[]>([]);
  const [open, setOpen] = useState(false);
  const [orderNumber, setOrderNumber] = useState("");
  const [description, setDescription] = useState("");
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const current = tickets.find((ticket) => ticket.id === selectedId) ?? tickets[0];

  useEffect(() => {
    const controller = new AbortController();
    void api(`/orders/${user.id}`, { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) setOrders(orderSchema.array().parse(data));
    }).catch((error) => { if (!controller.signal.aborted) setError(errorText(error)); });
    return () => controller.abort();
  }, [user.id]);

  function create(example = false) {
    setError(""); setMessage(""); setKey(crypto.randomUUID());
    setOrderNumber(example ? "AB-0042" : "");
    setDescription(example ? "Meine Bestellung AB-0042 ist beschädigt angekommen. Kann ich Ersatz bekommen?" : "");
    setOpen(true);
  }

  async function submit(event: React.SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const ticket = ticketSchema.parse(await api("/tickets/", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": key },
        body: JSON.stringify({ order_number: orderNumber.trim() || null, text: description.trim() }),
      }));
      setSelectedId(ticket.id); setOpen(false); refresh();
      setMessage("Ticket erstellt. Die Verarbeitung startet automatisch.");
    } catch (error) { setError(errorText(error)); refresh(); }
    finally { setBusy(false); }
  }

  return (
    <div className="customer-dashboard">
      <div className="portal-header">
        <h2>Kundenportal</h2>
        <p className="portal-welcome">{user.demo_workspace_id ? "Willkommen im Demo-Shop" : user.email}</p>
        <button className="portal-create-ticket" onClick={() => create()}>Neue Anfrage</button>
        {user.demo_workspace_id && <button onClick={() => create(true)}>Beispiel: beschädigte Bestellung</button>}
      </div>
      <div className="portal-overview">
        {orders.map((order) => <div className="portal-info-card" key={order.id}><strong>{order.order_number}</strong><p>{order.status}</p></div>)}
      </div>
      {open && <form className="portal-ticket-form" onSubmit={(event) => { void submit(event); }}>
        <div className="portal-form-field">
          <label htmlFor="order-number">Bestellung (optional)</label>
          <input id="order-number" list="orders" value={orderNumber} onChange={(event) => { setOrderNumber(event.target.value); setKey(crypto.randomUUID()); }} placeholder="AB-0042" disabled={busy} pattern="[A-Z]{2}-[0-9]{4}" />
          <datalist id="orders">{orders.map((order) => <option key={order.id} value={order.order_number} />)}</datalist>
        </div>
        <div className="portal-form-field">
          <label htmlFor="ticket-description">Deine Anfrage</label>
          <textarea id="ticket-description" value={description} onChange={(event) => { setDescription(event.target.value); setKey(crypto.randomUUID()); }} minLength={10} maxLength={1000} required rows={6} disabled={busy} />
        </div>
        <button type="submit" disabled={busy}>{busy ? "Wird erstellt …" : "Anfrage absenden"}</button>
        <button type="button" disabled={busy} onClick={() => setOpen(false)}>Abbrechen</button>
      </form>}
      <h3>Deine Tickets</h3>
      {loading && <p role="status">Tickets werden geladen …</p>}
      {!loading && tickets.length === 0 && <p>Noch keine Tickets vorhanden.</p>}
      {tickets.length > 0 && <label>Ticket auswählen <select value={current?.id ?? ""} onChange={(event) => setSelectedId(event.target.value)}>
        {tickets.map((ticket) => <option key={ticket.id} value={ticket.id}>{ticket.text.slice(0, 60)} · {statusLabel(ticket.status)}</option>)}
      </select></label>}
      {current && <div className="portal-ticket-summary"><p>{current.text}</p><TicketProgress ticket={current} /></div>}
      <button className="portal-refresh" onClick={refresh} disabled={loading}>Aktualisieren</button>
      <button className="portal-logout" onClick={onLogout}>Abmelden</button>
      {message && <p role="status">{message}</p>}
      {(error || ticketError) && <p role="alert">{error || ticketError}</p>}
    </div>
  );
}
