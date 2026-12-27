import { useEffect, useState } from "react";
import "./App.css";
import LoginView from "./components/LoginView";
import { userSchema, type User } from "./types/user";
import CustomerDashboard from "./components/customer-dashboard/CustomerDashboard";
import SupportAgentDashboard from "./components/support-agent-dashboard/SupportAgentDashboard";
import RegistrationView from "./components/RegistrationView";
import { api, errorText, post } from "./utils/api";

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [registration, setRegistration] = useState(false);
  const [demoEnabled, setDemoEnabled] = useState(false);
  const [restoring, setRestoring] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void api("/auth/me").then((data) => {
      if (active) setUser(userSchema.parse(data));
    }).catch(() => {}).finally(() => { if (active) setRestoring(false); });
    void api("/demo/config").then((data) => {
      if (active && typeof data === "object" && data !== null && "enabled" in data) setDemoEnabled(data.enabled === true);
    }).catch(() => {});
    return () => { active = false; };
  }, []);

  async function demoAction(path: string, body?: unknown) {
    if (busy) return;
    setBusy(true); setError("");
    try { setUser(userSchema.parse(await post(path, body))); }
    catch (error) { setError(errorText(error)); }
    finally { setBusy(false); }
  }

  async function logout() {
    if (busy) return;
    setBusy(true); setError("");
    try { await post("/auth/logout"); setUser(null); }
    catch (error) { setError(errorText(error)); }
    finally { setBusy(false); }
  }

  return (
    <div className="main-app">
      {restoring ? <p role="status">Sitzung wird geladen …</p> : !user ? (
        <>
          {demoEnabled && <section className="demo-panel">
            <h1>SupportOps AI ausprobieren</h1>
            <p>Vom Kundenticket zum belegten Antwortentwurf. Ohne Registrierung, mit eigenen synthetischen Demo-Daten.</p>
            <p>Die Demo läuft eine Stunde und erlaubt bis zu zehn Tickets. Bitte keine persönlichen Daten eingeben. Anfragen werden von externen KI-Diensten verarbeitet.</p>
            <button disabled={busy} onClick={() => { void demoAction("/demo/start"); }}>Demo starten</button>
          </section>}
          <LoginView onLogin={setUser} />
          <button onClick={() => setRegistration((value) => !value)}>Konto erstellen</button>
          {registration && <div className="registration-overlay" onClick={() => setRegistration(false)}>
            <div className="modal-content" role="dialog" aria-modal="true" aria-label="Registrierung" onClick={(event) => event.stopPropagation()}>
              <RegistrationView />
              <button onClick={() => setRegistration(false)}>Schließen</button>
            </div>
          </div>}
        </>
      ) : (
        <>
          {user.demo_workspace_id && <section className="demo-panel" aria-label="Demo-Steuerung">
            <strong>Demo-Modus · nur synthetische Daten</strong>
            <p>1. Kundenanfrage erstellen → 2. Supportansicht öffnen → 3. Entwurf und Quellen prüfen.</p>
            <button disabled={busy || user.user_role === "customer"} onClick={() => { void demoAction("/demo/role", { role: "customer" }); }}>Kundenansicht</button>
            <button disabled={busy || user.user_role === "support_agent"} onClick={() => { void demoAction("/demo/role", { role: "support_agent" }); }}>Supportansicht</button>
            <button disabled={busy} onClick={() => { void demoAction("/demo/start"); }}>Demo neu starten</button>
            <p>Ein Neustart beginnt mit leeren Tickets und neuen Beispieldaten. Alte Demo-Daten laufen automatisch ab.</p>
          </section>}
          {user.user_role === "customer" ? <CustomerDashboard key={user.id} user={user} onLogout={() => { void logout(); }} />
            : <SupportAgentDashboard key={user.id} user={user} onLogout={() => { void logout(); }} />}
        </>
      )}
      {busy && <p role="status">Bitte warten …</p>}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

export default App;
