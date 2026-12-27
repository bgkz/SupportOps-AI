import { useCallback, useEffect, useState } from "react";
import { ticketSchema, type Ticket } from "../types/tickets";
import { api, errorText } from "../utils/api";

export function useTickets(path: string) {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let running = false;
    async function load() {
      if (running) return;
      running = true;
      try {
        const data = await api(path, { signal: controller.signal });
        const result = ticketSchema.array().safeParse(data);
        if (!result.success) throw new Error("Unerwartetes Ticketformat vom Server.");
        if (!controller.signal.aborted) { setTickets(result.data); setError(""); }
      } catch (error) {
        if (!controller.signal.aborted) setError(errorText(error));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
        running = false;
      }
    }
    void load();
    const timer = window.setInterval(() => { void load(); }, 3000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [path, revision]);

  const refresh = useCallback(() => { setLoading(true); setRevision((value) => value + 1); }, []);
  const updateTicket = useCallback((ticket: Ticket) => {
    setTickets((current) => current.map((item) => item.id === ticket.id ? ticket : item));
    setRevision((value) => value + 1);
  }, []);
  return { tickets, loading, error, refresh, updateTicket };
}
