# SupportOps AI

Ein KI-gestützter Support-Copilot für einen fiktiven Onlinehändler. SupportOps AI klassifiziert Kundenanfragen, prüft Bestelldaten, durchsucht eine Wissensbasis und erstellt Antwortentwürfe mit Quellen für die menschliche Prüfung.

**Live-Anwendung:** [support-ops.de](https://support-ops.de)

Das Portfolio-Projekt verbindet Backend-Entwicklung, Retrieval-Augmented Generation (RAG), persistente Workflows und Cloud-Deployment. Die [Projektbeschreibung](SupportOps-AI.pdf) definiert das Zielbild und sieben Entwicklungsetappen. Diese README beschreibt den aktuellen Stand; noch offene Teile stehen in der Roadmap.

## Beispielablauf

> „Meine Bestellung AB-0042 ist beschädigt angekommen. Kann ich Ersatz bekommen?“

1. Der Kunde erstellt ein Ticket in der React-Oberfläche.
2. FastAPI speichert das Ticket und stellt einen Hintergrundjob in Redis/RQ ein.
3. Der Worker klassifiziert die Anfrage und ermittelt eine Bestellnummer aus dem Tickettext.
4. Der Workflow sucht die Bestellung im Kontext des Kunden.
5. Ein lokales Embedding-Modell wandelt den Tickettext in einen Suchvektor um. Qdrant liefert passende Wissensabschnitte.
6. Das Sprachmodell erstellt einen strukturierten Antwortentwurf mit Quellen-IDs. Der Code prüft, ob die genannten IDs zu den abgerufenen Quellen gehören.
7. Entwurf, Quellen und Prüfgrund werden gespeichert und im Support-Dashboard angezeigt. Der Workflow wartet auf eine menschliche Entscheidung.

Bei fehlender Bestellnummer, unbekannter Bestellung, niedriger Klassifikationssicherheit oder fehlenden Quellen wird eine manuelle Prüfung vermerkt. Technische FAQ können ohne Bestellnummer verarbeitet werden.

**Aktuelle Grenze:** Freigabe und Ablehnung sind im Support-Dashboard mit der API und der persistenten Workflow-Wiederaufnahme verbunden. Sie speichern eine menschliche Entscheidung. Ersatzlieferungen, Erstattungen und der Versand von Antwortentwürfen werden nicht automatisch ausgeführt.

## Kundendemo

Ein optionaler Demo-Zugang erstellt pro Besucher einen eigenen Bereich mit synthetischem Kundenkonto, Supportkonto und drei Bestellungen. Besucher können ohne Registrierung zwischen Kunden- und Supportansicht wechseln. Tickets und geöffnete Details aktualisieren sich automatisch; technische Fehler werden sichtbar angezeigt. Demo-Zugänge laufen nach einer Stunde ab und haben Nutzungslimits.

Der Zugang ist standardmäßig deaktiviert (`DEMO_ENABLED=false`). Aktivierung, Migration, Bereinigung und Demo-Skript stehen in [docs/DEMO.md](docs/DEMO.md); vorbereitete manuelle Prüffälle in [docs/demo-cases.md](docs/demo-cases.md).

## Funktionen und Technologien

- **Oberfläche:** React, TypeScript, Vite und Zod; Registrierung, E-Mail-Bestätigung, Login, Kunden- und Support-Dashboard mit Tickets, Bestellungen, Entwürfen und Quellen.
- **API und Datenhaltung:** FastAPI, Pydantic, PostgreSQL, SQLAlchemy und Alembic. Kunden greifen auf ihre eigenen Tickets und Bestellungen zu; Supportansichten sind rollenbasiert geschützt.
- **Authentifizierung:** Argon2-Passwort-Hashes und Redis-Sessions mit HttpOnly-Cookies; im HTTPS-Deployment zusätzlich Secure-Cookies.
- **Klassifikation:** TypeSafe SDK für beschädigte Ware, Rückgabe/Erstattung, Lieferstatus, Rechnung/Zahlung, technische FAQ und fachfremde Anfragen.
- **Retrieval:** Qdrant mit Dense Search und dem lokalen Modell `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 Dimensionen).
- **Antwortgenerierung:** OpenAI hinter einer eigenen Service-Schnittstelle mit Pydantic-validierten Entwürfen. Das verwendete Modell steht in `backend/config.py`.
- **Workflow:** LangGraph mit PostgreSQL-Checkpoints und Interrupts für Freigaben.
- **Hintergrundjobs:** Redis/RQ mit separatem Worker und standardmäßig 300 Sekunden Job-Timeout; Resend für Bestätigungsmails.
- **Betrieb:** Docker Compose, Caddy, AWS Lightsail und GitHub Actions für CI/CD.

## Architektur

```mermaid
flowchart LR
    Browser[React im Browser] --> Caddy[Caddy: HTTPS und statische Dateien]
    Caddy -->|/api| API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Redis[(Redis: Sessions und RQ)]
    Redis --> Worker[RQ-Worker / LangGraph]
    Worker --> DB
    Worker --> Qdrant[(Qdrant: Wissensindex)]
    Worker --> TypeSafe[TypeSafe: Klassifikation]
    Worker --> OpenAI[OpenAI: Antwortentwurf]
    Worker --> Resend[Resend: Bestätigungsmails]
```

Bestelldaten liegen aktuell in der eigenen PostgreSQL-Datenbank. Eine externe Shop-Integration gehört zum weiteren Ausbau.

## Lokal starten

Voraussetzungen: Git, Docker Desktop mit laufender Linux-Container-Engine und API-Schlüssel für OpenAI, TypeSafe und Resend. Alle Docker-Befehle aus dem Projekt-Hauptordner ausführen.

### 1. Repository und Konfiguration

```powershell
git clone https://github.com/bgkz/SupportOps-AI.git
cd SupportOps-AI
```

Datei `backend/.env` anlegen:

```dotenv
DATABASE_USER=supportops
DATABASE_PASSWORD=HIER_EIN_LANGES_ZUFAELLIGES_PASSWORT
DATABASE_NAME=supportops
BACKEND_API_KEY=HIER_EIN_LANGER_ZUFAELLIGER_SCHLUESSEL

OPENAI_API_KEY=HIER_DEIN_OPENAI_KEY
TYPESAFE_API_KEY=HIER_DEIN_TYPESAFE_KEY
RESEND_API_KEY=HIER_DEIN_RESEND_KEY

MAIL_BACKEND=resend
BASE_BACKEND_URL=http://localhost:8000
RQ_QUEUE_NAME=default
SESSION_COOKIE_SECURE=false
```

Für das Datenbankpasswort einen zufälligen Hex-Wert verwenden, da Compose daraus eine Verbindungs-URL zusammensetzt. Sonderzeichen in URL-Zugangsdaten müssten korrekt kodiert werden. API-Schlüssel bleiben ausschließlich in der Konfiguration; `.env`-Dateien sind von Git und Docker-Builds ausgeschlossen.

Compose setzt `DATABASE_URL`, `REDIS_URL` und `QDRANT_CLIENT_URL` auf die internen Dienstnamen. Für direkt auf dem Host gestartete Python-Prozesse müssen diese Variablen separat auf erreichbare lokale Adressen gesetzt werden.

Für das Entwicklungsfrontend außerdem `frontend/.env` anlegen:

```dotenv
VITE_BACKEND_URL=http://localhost:8000
```

Die E-Mail-Bestätigung benötigt einen funktionierenden Resend-Zugang. Der Absender ist aktuell `onboarding@resend.dev`; Empfängerbeschränkungen des Resend-Testbetriebs beachten. Für beliebige Empfänger muss ein eigener verifizierter Absender eingerichtet werden.

### 2. Images bauen und Infrastruktur starten

```powershell
docker compose --env-file backend/.env build backend worker
docker compose --env-file backend/.env up -d db redis qdrant
```

Vor der Migration warten, bis PostgreSQL Verbindungen annimmt. `depends_on` in der aktuellen Konfiguration garantiert nur die Startreihenfolge, nicht die Bereitschaft der Dienste.

### 3. Datenbank und Wissensindex initialisieren

```powershell
docker compose --env-file backend/.env run --rm --no-deps backend alembic -c backend/alembic.ini upgrade head
docker compose --env-file backend/.env run --rm --no-deps worker python -m backend.scripts.index_knowledge
```

Der Import liest die Markdown-Dateien aus `backend/knowledge`, teilt sie nach Überschriften auf und speichert Embeddings samt Quellinformationen in der Collection `support_knowledge`. Beim ersten Import wird das Embedding-Modell heruntergeladen. Erstinstallation und KI-Abhängigkeiten können größere Downloads verursachen.

### 4. Anwendung starten

```powershell
docker compose --env-file backend/.env up -d
```

- Frontend: [localhost:5173](http://localhost:5173)
- API-Dokumentation: [localhost:8000/docs](http://localhost:8000/docs)

Ein Konto registrieren, die E-Mail-Adresse bestätigen und anmelden oder den optionalen Demo-Zugang aktivieren. Eine frische Datenbank enthält zunächst keine Nutzer oder Bestellungen. Der Demo-Zugang legt synthetische Daten automatisch an; für reguläre Konten müssen Supportrollen und kundenspezifische Testbestellungen separat angelegt werden. Die öffentliche Registrierung erstellt Kundenkonten.

Für einen ersten Entwurf ohne Bestelldaten kann eine technische FAQ verwendet werden. Bei bestellbezogenen Anliegen eine vorhandene, dem Kunden zugeordnete Bestellung verwenden. Die Bestellnummer auch im Tickettext nennen, da der Workflow sie aus dem Text extrahiert.

### Entwicklung und Diagnose

Frontend-Änderungen werden über das eingebundene Verzeichnis von Vite übernommen. Backend-Code wird ins Image kopiert; nach Änderungen neu bauen:

```powershell
docker compose --env-file backend/.env up -d --build backend worker
docker compose --env-file backend/.env logs --tail 100 backend worker
docker compose --env-file backend/.env ps
```

Container stoppen, ohne die Daten-Volumes zu löschen:

```powershell
docker compose --env-file backend/.env down
```

`down -v` löscht auch die Volumes mit Datenbank, Redis und Wissensindex. Den Entwicklungs-Stack nicht unverändert öffentlich betreiben: Er veröffentlicht unter anderem den PostgreSQL-Port für lokale Werkzeuge.

## Tests und CI

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) führt bei Pull Requests und Pushes auf `main` aus:

- Backend-Tests mit pytest und einer separaten PostgreSQL-Testdatenbank.
- Frontend-Linting mit ESLint und den TypeScript-/Vite-Produktionsbuild.

Frontend-Prüfungen lokal:

```powershell
cd frontend
npm ci
npm run lint
npm run build
```

Für Backend-Tests Python 3.12 und `backend/requirements.txt` installieren. Der vollständige Testlauf lautet vom Projekt-Hauptordner aus `python -m pytest backend/tests -q`. Er benötigt insbesondere `TEST_DATABASE_URL` für eine separate Testdatenbank; die CI-Datei enthält die Referenzkonfiguration. Niemals die produktive Datenbank als Testdatenbank verwenden.

Die Tests decken unter anderem Schemas, Passwörter, API-Zugriff, Repositories, Hintergrundjobs und Workflow-Wiederaufnahme ab. Sie ersetzen noch keine systematische Qualitätsmessung der KI-Antworten.

## Deployment und CD

Der aktuelle Testbetrieb läuft auf AWS Lightsail mit Ubuntu, fester IPv4-Adresse und der Domain [support-ops.de](https://support-ops.de). [`docker-compose.prod.yml`](docker-compose.prod.yml) verwendet Produktionsimages, interne Datenbankdienste und Neustartregeln. [`frontend/Caddyfile.prod`](frontend/Caddyfile.prod) liefert das Frontend aus und leitet `/api/*` an FastAPI weiter.

Caddy verwaltet HTTPS-Zertifikate automatisch und speichert sie im Volume `caddy_data`. Öffentlich veröffentlicht werden TCP-Port 80 und 443. Backend, PostgreSQL, Redis und Qdrant erhalten keine direkten öffentlichen Portfreigaben. Produktionscookies sind auf `Secure` gesetzt; E-Mail-Bestätigungslinks verwenden die öffentliche API-Adresse.

Die Produktionskonfiguration ist aktuell auf `support-ops.de` zugeschnitten. Für ein eigenes Deployment müssen Domain, DNS, Firewall, Server-`.env`, Caddy-Konfiguration und CD-Prüfungen angepasst werden. Die lokale Entwicklungsumgebung verwendet weiterhin `docker-compose.yml`.

### Automatischer Ablauf

Nach einem Merge auf `main` und erfolgreicher CI ruft GitHub Actions den [CD-Workflow](.github/workflows/cd.yml) auf:

1. SSH-Verbindung mit geprüftem Host-Schlüssel herstellen.
2. Den geprüften Commit auswählen; bei einem bereits neueren `main`-Stand den Lauf überspringen.
3. Backend-, Worker- und Frontend-Images auf dem Server bauen.
4. PostgreSQL mit `pg_dump` nach `~/supportops-backups` sichern.
5. Alembic-Migrationen ausführen und die drei Anwendungsdienste aktualisieren.
6. HTTPS-Erreichbarkeit von Website und API sowie den laufenden Worker-Container prüfen.

Deployments verwenden das GitHub-Environment `production` mit den Secrets `SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY` und `SSH_KNOWN_HOSTS`. Sie laufen nacheinander. Server-Konfiguration und API-Schlüssel bleiben in `backend/.env` auf dem Server.

Die CD erwartet einen bereits initialisierten Server mit Docker Compose, laufender Infrastruktur, migrierter Datenbank und importiertem Wissensindex. Unter Ubuntu werden Docker-Befehle im aktuellen Setup mit `sudo` ausgeführt. Statusprüfung auf dem Server:

```bash
cd ~/SupportOps-AI
sudo docker compose -f docker-compose.prod.yml --env-file backend/.env ps
```

Die Sicherung umfasst nur PostgreSQL und liegt auf demselben Server. Externe Sicherungen, Aufbewahrungsregeln und ein dokumentierter Wiederherstellungstest stehen noch aus. Es gibt keinen automatischen Rollback. Migrationen müssen mit dem laufenden Vorgängerstand verträglich sein; beim Neustart kann eine kurze Unterbrechung entstehen. Änderungen an Wissensdateien erfordern einen separaten Indeximport, Infrastrukturänderungen eine eigene Prüfung.

## Technische Entscheidungen und Grenzen

- **Direkter Qdrant-Client:** Retrieval ist als eigener Workflow-Schritt sichtbar. Aktuell werden die drei nächsten Treffer per Dense Search abgefragt; Sparse-, Hybrid-Suche und Reranking sind noch nicht umgesetzt.
- **Getrennter API- und Worker-Prozess:** KI-Verarbeitung blockiert nicht den HTTP-Request. Beide Prozesse verwenden dasselbe Backend-Dockerfile mit unterschiedlichen Startbefehlen.
- **Persistierte Freigabe:** LangGraph speichert den Zustand in PostgreSQL. Die Backend-Freigabe verwendet den angemeldeten Supportnutzer; widersprüchliche wiederholte Entscheidungen werden abgelehnt. Eine genau einmal ausgeführte Shop-Schreibaktion ist damit noch nicht implementiert.
- **Quellenprüfung:** Der Code validiert Quellen-IDs gegen die abgerufenen Treffer. Das belegt allein noch nicht, dass jede Aussage fachlich durch die Quelle gestützt wird.
- **Wiederholbarer Import:** Deterministische IDs vermeiden zusätzliche Punkte bei identischem Import. Veraltete Chunks bei gekürzten oder gelöschten Dokumenten werden derzeit nicht automatisch entfernt.
- **Demo-Daten und Betrieb:** Das Projekt befindet sich im Ausbau. Noch keine Zusage für Produktions-SLAs, vollständige Fehlerbehandlung aller Providerfehler oder automatisierte Geschäftsaktionen. Nur synthetische Testdaten verwenden; Tickettexte und Kontext werden an externe KI-Dienste übertragen.

## Roadmap aus der Projektbeschreibung

Die sieben Etappen aus [SupportOps-AI.pdf](SupportOps-AI.pdf) bleiben die Orientierung für den weiteren Ausbau:

1. **Fachliche Regeln und API:** bestehende Nutzer-, Ticket- und Bestellfunktionen um weitere Rechte- und Missbrauchstests ergänzen.
2. **Versionierte Ingestion:** Text-PDFs, Dokumentversionen, Hashes, Zugriffskontext, Importstatus und Entfernen veralteter Chunks ergänzen.
3. **Retrieval vergleichen:** separaten Suchendpunkt, Sparse/BM25, Hybrid Search mit Reciprocal Rank Fusion und optional Reranking untersuchen.
4. **Belegte Entwürfe evaluieren:** inhaltliche Quellenunterstützung, Rückfragen und Verhalten bei unzureichenden Informationen messen.
5. **Tools und Freigaben ausbauen:** konkrete Aktionsvorschläge speichern und berechtigte Shop-Schreibaktionen idempotent ausführen. Die Oberfläche zum Prüfen der Entwürfe ist angebunden.
6. **Evaluation und Fehlerexperimente:** ein geprüftes Entwicklungs- und Testset mit etwa 100 bis 150 Fällen aufbauen; F1, Recall@5, MRR, Antwortqualität, Latenzen und Kosten messen. Timeouts, Rate Limits, Prompt Injection und Wiederaufnahme nach Neustarts testen.
7. **Portfolio und Betrieb:** Demo-Video, Evaluationsergebnisse und Regressionstest-Beispiele dokumentieren; Monitoring, externe Backups und Wiederherstellung ergänzen.

## Projektstruktur

```text
backend/
  routes/          HTTP-Endpunkte und Zugriffsprüfungen
  schemas/         Pydantic-Ein- und Ausgabemodelle
  services/        Fachlogik und externe Dienste
  repositories/    Datenbankzugriffe
  models/          SQLAlchemy-Modelle
  jobs/            Hintergrundjobs
  workflows/       LangGraph-Ticketworkflow
  knowledge/       Markdown-Wissensbasis
  scripts/         Wissensimport und Workflow-Wiederaufnahme
  migrations/      Alembic-Migrationen
  tests/           Unit-, Integrations- und weitere Tests
frontend/
  src/             React-Oberfläche
  Dockerfile       Produktionsbuild mit Caddy
  Caddyfile        Lokaler HTTP-Betrieb
  Caddyfile.prod   Öffentliche HTTPS-Konfiguration
.github/workflows/ CI und CD
docker-compose.yml
docker-compose.prod.yml
SupportOps-AI.pdf   Projektkonzept und Zielbild
```
