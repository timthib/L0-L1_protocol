import { NavLink, Route, Routes } from "react-router-dom";
import { ExplainerPage } from "./pages/ExplainerPage";
import { LivePage } from "./pages/LivePage";
import { PlanPage } from "./pages/PlanPage";
import { ResultsPage } from "./pages/ResultsPage";
import { SearchPage } from "./pages/SearchPage";

export function App() {
  return (
    <div className="shell">
      <header className="top">
        <div className="brand">
          <p className="eyebrow">L0-L1</p>
          <p className="brand-title">Monitor</p>
        </div>
        <nav className="nav" aria-label="Sections">
          <NavLink to="/" end>
            Explainer
          </NavLink>
          <NavLink to="/plan">Test plan</NavLink>
          <NavLink to="/search">Search</NavLink>
          <NavLink to="/live">Live run</NavLink>
          <NavLink to="/results">Results</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<ExplainerPage />} />
          <Route path="/plan" element={<PlanPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/live" element={<LivePage />} />
          <Route path="/results" element={<ResultsPage />} />
        </Routes>
      </main>
    </div>
  );
}
