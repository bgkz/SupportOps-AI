# Demo starten und prüfen

Der Demo-Zugang ist standardmäßig deaktiviert. Zum Aktivieren in `backend/.env` ergänzen:

```dotenv
DEMO_ENABLED=true
```

Nach Codeänderungen aus dem Projektordner bauen und migrieren. Die bestehende Infrastruktur muss laufen:

```powershell
docker compose --env-file backend/.env build backend worker demo-cleanup
docker compose --env-file backend/.env run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head
docker compose --env-file backend/.env up -d backend worker frontend demo-cleanup
```

Den Wissensindex wie in der README beschrieben importieren, falls er noch leer ist. Die Demo nutzt den bestehenden KI-Workflow und benötigt funktionierende Provider-Zugänge und Qdrant. Es gibt keine vorgetäuschten KI-Ergebnisse im Demo-Modus.

Die Startseite bietet „Demo starten“. Pro Start entstehen ein eigener synthetischer Kunde, ein eigener Supportmitarbeiter und drei Bestellungen: AB-0042 (zugestellt), AB-0043 (versendet), AB-0044 (in Bearbeitung). Bestellnummern sind innerhalb eines Kundenkontos eindeutig. Normale Supportkonten sehen ausschließlich reguläre Tickets; Demo-Supportkonten ausschließlich die Tickets ihres eigenen Demo-Bereichs. Ein Rollenwechsel über `/demo/role` ist ausschließlich innerhalb des aktuellen Demo-Bereichs möglich.

## Zwei-Minuten-Ablauf

1. Demo starten und „Beispiel: beschädigte Bestellung“ wählen.
2. Die vorbereitete Anfrage absenden. Sie wird tatsächlich verarbeitet.
3. „Supportansicht“ öffnen. Liste und geöffnete Details werden alle drei Sekunden aktualisiert.
4. Antwortentwurf, Prüfgrund und aufklappbare Wissensquellen zeigen.
5. „Entwurf freigeben“ oder „Ablehnen / eskalieren“ wählen. Die Entscheidung wird im persistenten Workflow gespeichert. Es werden keine Nachrichten versendet, Erstattungen veranlasst oder Ersatzlieferungen ausgeführt.

Bei fehlendem Entwurf sind Entscheidungen deaktiviert. Tickets können wegen fehlender Bestellnummer, fehlender Quellen oder geringer Klassifikationssicherheit eine manuelle Prüfung benötigen. Technische Fehler werden als `failed` angezeigt. Nach zehn Minuten ohne Abschluss werden hängen gebliebene Tickets beim nächsten Abruf als fehlgeschlagen markiert. Neue Anfragen können anschließend erstellt werden; fehlgeschlagene KI-Aufträge werden nicht automatisch kostenpflichtig wiederholt.

## Daten, Ablauf und Limits

- Ein Demo-Bereich läuft nach einer Stunde ab. Ein Rollenwechsel verlängert diese Frist nicht. „Demo neu starten“ erzeugt einen neuen leeren Bereich; der alte Zugang wird widerrufen.
- Bis zu zehn neue Ticketanfragen pro Demo-Bereich; zusätzlich maximal 200 Demo-Ticketanfragen pro Stunde insgesamt.
- Bis zu fünf Demo-Starts pro Verbindungsadresse und Stunde, zusätzlich 100 Starts pro Stunde insgesamt. Ungeprüfte Forwarding-Header werden ignoriert. Hinter dem aktuellen Reverse Proxy teilen Besucher deshalb konservativ das Startlimit der Proxy-Adresse. Die Limits stehen in `backend/config.py`; vor höherem Traffic eine bewusst konfigurierte, vertrauenswürdige Proxy-IP-Auflösung ergänzen.
- Redis zählt Limits atomar mit Ablaufzeit. Ungültige Anfragen können einen Versuch verbrauchen. Ein Retry mit demselben Idempotency-Key erstellt keinen zweiten Hintergrundauftrag.
- `demo-cleanup` entfernt stündlich ausschließlich abgelaufene Demo-Daten, einschließlich Workflow-Checkpoints. Eine zusätzliche Schonfrist von zehn Minuten lässt laufende Aufträge auslaufen. Redis-Sessions und Limitzähler verfallen automatisch.
- Zum sofortigen Deaktivieren `DEMO_ENABLED=false` setzen und Backend neu erstellen/starten. Demo-Sessions werden dann ebenfalls abgewiesen. Der Cleanup kann weiterlaufen.
- Bitte ausschließlich synthetische Daten eingeben. Tickettexte werden an externe KI-Dienste übertragen. Ein erfundener Firmenname oder eine Demo-Kennung macht personenbezogene Eingaben nicht automatisch synthetisch.

## Seed und manuelle Bereinigung

Für lokale Datenprüfungen gibt es einen idempotenten Seed mit festem Bereich; wiederholte Ausführung erzeugt keine Duplikate:

```powershell
docker compose --env-file backend/.env run --rm --no-deps backend python -m backend.scripts.seed_demo
docker compose --env-file backend/.env run --rm --no-deps backend python -m backend.scripts.cleanup_demos
```

Der Seed veröffentlicht keine Passwörter. Der Browser-Zugang erstellt über „Demo starten“ automatisch einen frischen Bereich; die feste Seed-Kennung ist kein öffentlicher Supportzugang. Für getrennte lokale Fixtures kann `--workspace UUID` angegeben werden.

## Prüfung vor der Vorführung

Die automatischen Tests prüfen Datenisolation, Seed-Idempotenz, Ablauf, Rollenwechsel, Limits, Session-Löschung, Verarbeitung, Zeitüberschreitungen und persistierte Freigaben. Der Integrationstest für Ticket → Entwurf → Freigabe nutzt echte PostgreSQL- und LangGraph-Zustände; externe KI und Suche sind dort kontrolliert ersetzt. Das ist keine Messung der tatsächlichen KI-Antwortqualität.

Die Fälle in [demo-cases.md](demo-cases.md) vor einer Vorführung mit den echten Providern prüfen und Ergebnisse dokumentieren. Pro Demo-Bereich sind zehn Anfragen möglich; für die restlichen Fälle einen neuen Bereich starten. Keine Zeitersparnis oder Qualitätsquote ohne Messung behaupten.

Die Migration ergänzt `users.demo_workspace_id`, den Status `FAILED` und ersetzt die globale Eindeutigkeit von Bestellnummern durch `(user_id, order_number)`. Vor einem Deployment sichern und die Migration prüfen. Ein Downgrade auf globale Bestellnummern schlägt bei gleichen Nummern in mehreren Demo-Bereichen bewusst fehl, statt Daten zu löschen. Das zusätzliche Enum-Label bleibt bei einem Downgrade erhalten. Main und Live-Deployment werden durch lokale Arbeit an diesem Branch nicht aktualisiert.
