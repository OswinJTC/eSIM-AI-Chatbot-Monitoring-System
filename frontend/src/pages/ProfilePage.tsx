import { useState } from "react";
import { Me, updatePassword, updateProfile, uploadAvatar } from "../api/client";

export function ProfilePage({
  user,
  onUpdated,
}: {
  user: Me | null;
  onUpdated: (user: Me) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [avatarBusy, setAvatarBusy] = useState(false);
  const [profileBusy, setProfileBusy] = useState(false);
  const [passwordBusy, setPasswordBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [name, setName] = useState(user?.name ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  async function submitAvatar(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setAvatarBusy(true);
    setErr(null);
    setSaved(false);
    try {
      const updated = await uploadAvatar(file);
      onUpdated(updated);
      setFile(null);
      setSaved(true);
    } catch (e) {
      setErr(String(e));
    } finally {
      setAvatarBusy(false);
    }
  }

  async function submitProfile(e: React.FormEvent) {
    e.preventDefault();
    setProfileBusy(true);
    setErr(null);
    setSaved(false);
    try {
      const updated = await updateProfile({ name, email });
      onUpdated(updated);
      setSaved(true);
    } catch (e) {
      setErr(String(e));
    } finally {
      setProfileBusy(false);
    }
  }

  async function submitPassword(e: React.FormEvent) {
    e.preventDefault();
    setPasswordBusy(true);
    setErr(null);
    setSaved(false);
    try {
      await updatePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setSaved(true);
    } catch (e) {
      setErr(String(e));
    } finally {
      setPasswordBusy(false);
    }
  }

  if (!user) {
    return (
      <div className="page">
        <div className="chart-empty">Sign in to edit your profile</div>
      </div>
    );
  }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Profile</h1>
          <p className="page-sub">Manage your account details, avatar, and password.</p>
        </div>
      </header>

      <section className="profile-panel">
        <div className="profile-avatar-lg">
          {user.avatar_url ? (
            <img src={cacheBust(user.avatar_url)} alt={`${user.name} avatar`} />
          ) : (
            initials(user.name)
          )}
        </div>
        <div className="profile-copy">
          <h2>{user.name}</h2>
          <p>{user.email}</p>
          <span>{user.role}</span>
        </div>
      </section>

      {err && <div className="error profile-message">{err}</div>}
      {saved && <div className="success profile-message">Account updated</div>}

      <div className="profile-grid">
        <form className="profile-card" onSubmit={submitProfile}>
          <h2>Account details</h2>
          <div className="profile-kv">
            <span>User ID</span>
            <code>{user.id}</code>
          </div>
          <div className="profile-kv">
            <span>Role</span>
            <b>{user.role}</b>
          </div>
          <div className="profile-kv">
            <span>Created</span>
            <b>{formatDate((user as Me & { created_at?: string }).created_at)}</b>
          </div>
          <label>
            Name
            <input
              className="text-input"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <label>
            Email
            <input
              className="text-input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <button className="btn primary" disabled={profileBusy}>
            {profileBusy ? "Saving..." : "Save details"}
          </button>
        </form>

        <form className="profile-card" onSubmit={submitAvatar}>
          <h2>Avatar</h2>
          <label>
            Avatar image
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <button className="btn primary" disabled={!file || avatarBusy}>
            {avatarBusy ? "Uploading..." : "Upload avatar"}
          </button>
          <p className="form-hint">JPEG, PNG, or WebP. Max 2MB.</p>
        </form>

        <form className="profile-card" onSubmit={submitPassword}>
          <h2>Password</h2>
          <label>
            Current password
            <input
              className="text-input"
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
            />
          </label>
          <label>
            New password
            <input
              className="text-input"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              minLength={8}
            />
          </label>
          <button
            className="btn primary"
            disabled={passwordBusy || !currentPassword || newPassword.length < 8}
          >
            {passwordBusy ? "Updating..." : "Change password"}
          </button>
          <p className="form-hint">Minimum 8 characters.</p>
        </form>
      </div>
    </div>
  );
}

function initials(name: string): string {
  return (name.trim().split(/\s+/)[0]?.[0] || "U").toUpperCase();
}

function cacheBust(url: string): string {
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}v=${Date.now()}`;
}

function formatDate(value?: string): string {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}
