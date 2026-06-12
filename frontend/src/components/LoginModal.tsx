import { useState } from "react";
import { login } from "../api/client";

export function LoginModal({
  onClose,
  onLoggedIn,
}: {
  onClose: () => void;
  onLoggedIn: () => void;
}) {
  const [email, setEmail] = useState("demo@esim.test");
  const [password, setPassword] = useState("demo1234");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const res = await login(email, password);
      localStorage.setItem("token", res.access_token);
      onLoggedIn();
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="modal-backdrop"
      onClick={onClose}
    >
      <form className="login" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <h1>Sign in</h1>
        {err && <div className="error">{err}</div>}
        <input
          type="email" required value={email}
          onChange={(e) => setEmail(e.target.value)} placeholder="email"
        />
        <input
          type="password" required value={password}
          onChange={(e) => setPassword(e.target.value)} placeholder="password"
        />
        <button className="btn primary" disabled={busy} style={{ width: "100%" }}>
          {busy ? "Signing in..." : "Sign in"}
        </button>
        <p className="login-hint">
          Demo: demo@esim.test / demo1234. Admin: admin@esim.test / admin1234.
        </p>
      </form>
    </div>
  );
}
