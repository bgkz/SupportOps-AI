export function statusLabel(status: string) {
  return ({ pending: "In Warteschlange", processing: "Wird verarbeitet", waiting_for_approval: "Menschliche Prüfung erforderlich", resolved: "Entwurf freigegeben", escalated: "Eskaliert", failed: "Verarbeitung fehlgeschlagen" } as Record<string, string>)[status] ?? status;
}

export function reviewReason(reason: string | null) {
  if (!reason) return "Noch nicht vorhanden";
  return ({
    low_classification_confidence: "Die Anfrage konnte nicht sicher eingeordnet werden.",
    missing_order_number: "Eine Bestellnummer fehlt.",
    order_not_found: "Keine passende Bestellung für diesen Kunden gefunden.",
    no_knowledge_sources: "Keine Wissensquellen gefunden.",
    draft_requires_review: "Der Entwurf benötigt eine fachliche Prüfung.",
    draft_ready: "Der Entwurf liegt zur menschlichen Freigabe bereit.",
    draft_approved: "Der Entwurf wurde freigegeben; kein automatischer Versand.",
    draft_rejected: "Der Entwurf wurde abgelehnt.",
    processing_failed: "Technischer Fehler. Bitte Anfrage später erneut erstellen.",
    processing_timeout: "Die Verarbeitung hat zu lange gedauert. Bitte erneut versuchen.",
    queue_unavailable: "Die Verarbeitung konnte nicht gestartet werden.",
    embedding_error: "Die Anfrage konnte nicht für die Wissenssuche vorbereitet werden.",
    search_knowledge_error: "Die Wissenssuche ist fehlgeschlagen.",
    draft_generation_error: "Die Antwortgenerierung ist fehlgeschlagen.",
  } as Record<string, string>)[reason] ?? "Manuelle Prüfung erforderlich.";
}
