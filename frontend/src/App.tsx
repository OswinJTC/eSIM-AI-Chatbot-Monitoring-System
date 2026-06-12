import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { clearAuthToken, getMe, Me } from "./api/client";
import { ChatPage } from "./pages/ChatPage";
import { LoginModal } from "./components/LoginModal";
import { AdminPage } from "./pages/AdminPage";
import { ProfilePage } from "./pages/ProfilePage";
import { ShopPage } from "./pages/ShopPage";
import { TracesPage } from "./pages/kairo/TracesPage";
import { ContextBudgetPage } from "./pages/kairo/ContextBudgetPage";
import { RagHealthPage } from "./pages/kairo/RagHealthPage";

export function App() {
  const [user, setUser] = useState<Me | null>(null);
  const [showLogin, setShowLogin] = useState(false);
  const navigate = useNavigate();

  async function refresh() {
    try {
      const me = await getMe();
      setUser(me);
    } catch {
      clearAuthToken();
      setUser(null);
    }
  }

  useEffect(() => {
    if (localStorage.getItem("token")) refresh();
  }, []);

  function logout() {
    clearAuthToken();
    setUser(null);
    navigate("/");
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">K</div>
          <div>
            <div className="brand-name">Kairo</div>
            <div className="brand-tag">AI Support Analytics</div>
          </div>
        </div>

        <nav className="side-nav">
          <div className="side-group">AI Observability</div>
          <NavLink to="/traces">Traces</NavLink>
          <NavLink to="/context-budget">Context Budget</NavLink>
          <NavLink to="/rag-health">RAG Health</NavLink>

          <div className="side-group">Workload</div>
          {user && <NavLink to="/shop">eSIM Shop</NavLink>}
          <NavLink to="/demo">Demo Chatbot</NavLink>
          {user?.role === "admin" && <NavLink to="/admin">RAG Documents</NavLink>}
        </nav>

        <div className="side-foot">
          <details className="external-tools">
            <summary>External tools</summary>
            <a href="http://localhost:9001/browser/kb-documents" target="_blank" rel="noreferrer">
              MinIO Documents
            </a>
            <a href="https://console.groq.com/dashboard/logs?cursor=" target="_blank" rel="noreferrer">
              Groq Logs
            </a>
            <a
              href="https://cloud.qdrant.io/accounts/265421fa-5492-4a94-b131-be18919b9f69/clusters/d3888625-a034-429c-a127-3cfa4b59e9e8/overview"
              target="_blank"
              rel="noreferrer"
            >
              Qdrant Cluster
            </a>
            <a href="https://dashboard.voyageai.com/usage" target="_blank" rel="noreferrer">
              Voyage Usage
            </a>
          </details>

          {user ? (
            <div className="user-block">
              <button
                type="button"
                className="side-user-row side-user-link"
                onClick={() => navigate("/profile")}
              >
                <span className="side-avatar">
                  {user.avatar_url ? (
                    <img src={user.avatar_url} alt={`${user.name} avatar`} />
                  ) : (
                    initials(user.name)
                  )}
                </span>
                <span>
                  <div className="user-name">{user.name}</div>
                  <div className="user-role">{user.role}</div>
                </span>
              </button>
              <button className="btn small" onClick={logout}>Sign out</button>
            </div>
          ) : (
            <button className="btn primary small" onClick={() => setShowLogin(true)}>
              Sign in
            </button>
          )}
        </div>
      </aside>

      <main className="main">
        <Routes>
          <Route path="/" element={<Navigate to="/traces" replace />} />
          <Route path="/traces" element={<TracesPage />} />
          <Route path="/traces/:requestId" element={<TracesPage />} />
          <Route path="/context-budget" element={<ContextBudgetPage />} />
          <Route path="/rag-health" element={<RagHealthPage />} />
          <Route path="/retrieval" element={<Navigate to="/rag-health" replace />} />
          <Route path="/gaps" element={<Navigate to="/rag-health" replace />} />
          <Route path="/tools" element={<Navigate to="/traces" replace />} />
          <Route path="/operations" element={<Navigate to="/traces" replace />} />
          <Route path="/vectors" element={<Navigate to="/rag-health" replace />} />
          <Route
            path="/demo"
            element={<ChatPage onRequireLogin={() => setShowLogin(true)} />}
          />
          <Route
            path="/shop"
            element={user ? <ShopPage /> : <Navigate to="/" replace />}
          />
          <Route
            path="/profile"
            element={<ProfilePage user={user} onUpdated={setUser} />}
          />
          <Route
            path="/admin"
            element={user?.role === "admin" ? <AdminPage /> : <Navigate to="/" replace />}
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>

      {showLogin && (
        <LoginModal
          onClose={() => setShowLogin(false)}
          onLoggedIn={() => {
            setShowLogin(false);
            refresh();
          }}
        />
      )}
    </div>
  );
}

function initials(name: string): string {
  return (name.trim().split(/\s+/)[0]?.[0] || "U").toUpperCase();
}
