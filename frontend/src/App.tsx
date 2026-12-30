import { useEffect, useState } from "react";
import { ModesProvider } from "./providers/ModesProvider";
import { ToastProvider } from "./providers/ToastProvider";
import { HomeView } from "./views/home/HomeView";
import { ResearchView } from "./views/research/ResearchView";
import { SettingsView } from "./views/settings/SettingsView";
import { SocialView } from "./views/social/SocialView";

export type View = "home" | "social" | "research" | "settings";

const icon = (paths: JSX.Element) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths}</svg>
);

type NavItem = { id: View; label: string; icon: JSX.Element };

/** The main tabs. A Reports tab is planned for later. */
const NAV: NavItem[] = [
  { id: "home", label: "Home", icon: icon(<path d="M3 9.5L12 3l9 6.5V20a1 1 0 01-1 1H4a1 1 0 01-1-1V9.5z" />) },
  { id: "social", label: "Social Media", icon: icon(<><circle cx="6" cy="12" r="2.5" /><circle cx="18" cy="6" r="2.5" /><circle cx="18" cy="18" r="2.5" /><path d="M8.7 10.7l6.6-3.4M8.7 13.3l6.6 3.4" /></>) },
  { id: "research", label: "Research", icon: icon(<><circle cx="11" cy="11" r="7" /><path d="M16.5 16.5L21 21" /></>) },
];

/** Setup rather than a main tab, so it sits apart at the bottom. */
const SETTINGS: NavItem = { id: "settings", label: "Settings", icon: icon(<><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0" /><circle cx="16" cy="6" r="2" /><circle cx="10" cy="12" r="2" /><circle cx="18" cy="18" r="2" /></>) };

function AppShell() {
  const [view, setView] = useState<View>(() => {
    const saved = localStorage.getItem("athena_view");
    return [...NAV, SETTINGS].some((n) => n.id === saved) ? (saved as View) : "home";
  });
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("athena_sidebar") === "collapsed");

  useEffect(() => { localStorage.setItem("athena_view", view); }, [view]);
  useEffect(() => { localStorage.setItem("athena_sidebar", collapsed ? "collapsed" : "open"); }, [collapsed]);

  const item = (n: NavItem) => (
    <button key={n.id} className={`sb-item ${view === n.id ? "on" : ""}`} title={n.label}
      aria-current={view === n.id ? "page" : undefined} onClick={() => setView(n.id)}>
      {n.icon}<span>{n.label}</span>
    </button>
  );

  return (
    <div className="shell">
      <nav className={`sidebar ${collapsed ? "collapsed" : ""}`}>
        <div className="sb-brand">
          <div className="sb-mark">{icon(<><path d="M12 2l9 5v10l-9 5-9-5V7l9-5z" /><path d="M3 7l9 5 9-5M12 12v10" /></>)}</div>
          <div className="sb-brand-text">
            <div className="sb-name">Marketing Agent</div>
            <div className="sb-org">UrbanSpace</div>
          </div>
        </div>
        <div className="sb-nav">{NAV.map(item)}</div>
        <div className="sb-spacer" />
        <div className="sb-nav sb-foot">
          {item(SETTINGS)}
          <button className="sb-item sb-toggle" onClick={() => setCollapsed(!collapsed)}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
            {icon(<path d="M11 17l-5-5 5-5M18 17l-5-5 5-5" />)}
          </button>
        </div>
      </nav>
      <main className="main">
        {view === "home" && <HomeView onNavigate={setView} />}
        {view === "social" && <SocialView />}
        {view === "research" && <ResearchView />}
        {view === "settings" && <SettingsView />}
      </main>
    </div>
  );
}

export function App() {
  return (
    <ToastProvider>
      <ModesProvider>
        <AppShell />
      </ModesProvider>
    </ToastProvider>
  );
}
