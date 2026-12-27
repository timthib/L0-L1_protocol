import { useEffect } from "react";
import { Link, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { REPO } from "./content/study";
import { DesignPage } from "./pages/DesignPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PlanPage } from "./pages/PlanPage";
import { ResultsPage } from "./pages/ResultsPage";
import { StatusPage } from "./pages/StatusPage";
import { useResults } from "./results/useResults";

const TITLES: Record<string, string> = {
  "/": "Guided LLM search, sealed test",
  "/design": "Design",
  "/plan": "Pre-registered plan",
  "/status": "Status",
  "/results": "Raw results",
};

function ScrollAndTitle() {
  const { pathname, hash } = useLocation();
  useEffect(() => {
    document.title = pathname === "/" ? "L0-L1 · Guided LLM search, sealed test" : `${TITLES[pathname] ?? "L0-L1"} · L0-L1`;
    if (hash) {
      document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView();
    } else {
      window.scrollTo(0, 0);
    }
  }, [pathname, hash]);
  return null;
}

export function App() {
  const results = useResults();
  return (
    <div className="site">
      <ScrollAndTitle />
      <header className="masthead">
        <div className="masthead-inner">
          <Link to="/" className="wordmark" aria-label="L0-L1, home">
            <span className="wordmark-mark" aria-hidden="true">
              L0<span>·</span>L1
            </span>
            <span className="wordmark-text">Sealed test of guided LLM search</span>
          </Link>
          <nav className="mainnav" aria-label="Sections">
            <NavLink to="/" end>
              Overview
            </NavLink>
            <NavLink to="/design">Design</NavLink>
            <NavLink to="/plan">Plan</NavLink>
            <NavLink to="/status">Status</NavLink>
            {results.state === "ok" ? <NavLink to="/results">Results</NavLink> : null}
          </nav>
        </div>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/design" element={<DesignPage />} />
          <Route path="/plan" element={<PlanPage />} />
          <Route path="/status" element={<StatusPage />} />
          <Route path="/live" element={<Navigate to="/status" replace />} />
          <Route path="/results" element={<ResultsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="footer">
        <div className="footer-inner">
          <p>
            A pre-registered study. Every choice that can touch the test was hashed before the search started.
          </p>
          <p>
            <a href={REPO}>Code, plan and deviation log on GitHub</a>
          </p>
        </div>
      </footer>
    </div>
  );
}
