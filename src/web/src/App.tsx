import { useEffect, useState } from "react";
import { apiGet } from "./api";
import { buildPermalink, DEFAULT_BOND_STATE, parseHashRoute } from "./bondState";
import { BatchPage } from "./pages/BatchPage";
import { CurvesPage } from "./pages/CurvesPage";
import { ElasticityPage } from "./pages/ElasticityPage";
import { HomePage } from "./pages/HomePage";
import { PricerPage } from "./pages/PricerPage";
import { SchedulePage } from "./pages/SchedulePage";
import { PageId, SharedBondState, VersionInfo } from "./types";

const NAV_ITEMS: { id: PageId; label: string }[] = [
  { id: "home", label: "Home" },
  { id: "pricer", label: "Bond Pricer" },
  { id: "schedule", label: "Schedule Inspector" },
  { id: "curves", label: "Curves & Market Data" },
  { id: "elasticity", label: "Elasticity Lab" },
  { id: "batch", label: "Batch & Performance" },
];

export function App() {
  const initial = parseHashRoute();
  const [page, setPage] = useState<PageId>(initial.page);
  const [bondState, setBondState] = useState<SharedBondState>(
    initial.bondState ?? DEFAULT_BOND_STATE
  );
  const [versionInfo, setVersionInfo] = useState<VersionInfo | null>(null);

  useEffect(() => {
    apiGet<VersionInfo>("/version")
      .then(setVersionInfo)
      .catch(() => {});
  }, []);

  useEffect(() => {
    const onHashChange = () => {
      const parsed = parseHashRoute();
      setPage(parsed.page);
      if (parsed.bondState) setBondState(parsed.bondState);
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigate = (nextPage: PageId) => {
    setPage(nextPage);
    window.history.replaceState(null, "", `#/${nextPage}`);
  };

  const copyPermalink = () => {
    const url = buildPermalink(page, bondState);
    window.history.replaceState(null, "", url.slice(url.indexOf("#")));
    return url;
  };

  return (
    <div>
      <header className="topbar">
        <div className="brand">
          Yubi Bond Pricing Engine <span>Problem 1 · Deterministic Fixed-Income Workbench</span>
        </div>
        <nav className="nav" aria-label="Primary">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-btn ${page === item.id ? "active" : ""}`}
              onClick={() => navigate(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="container">
        {page === "home" && (
          <HomePage
            bondState={bondState}
            setBondState={setBondState}
            onNavigate={navigate}
            versionInfo={versionInfo}
          />
        )}
        {page === "pricer" && (
          <PricerPage
            bondState={bondState}
            setBondState={setBondState}
            versionInfo={versionInfo}
            onCopyPermalink={copyPermalink}
            onNavigate={navigate}
          />
        )}
        {page === "schedule" && (
          <SchedulePage bondState={bondState} onCopyPermalink={copyPermalink} />
        )}
        {page === "curves" && (
          <CurvesPage bondState={bondState} onCopyPermalink={copyPermalink} />
        )}
        {page === "elasticity" && (
          <ElasticityPage bondState={bondState} onCopyPermalink={copyPermalink} />
        )}
        {page === "batch" && <BatchPage onCopyPermalink={copyPermalink} />}
      </main>
    </div>
  );
}
