import { useEffect, useMemo, useState } from "react";
import {
  EsimProduct,
  marketplaceAccount,
  marketplaceProducts,
  marketplacePurchase,
  UserEsimProfile,
  UserOrder,
} from "../api/client";
import { Pill, Section } from "../components/kairo";

export function ShopPage() {
  const [products, setProducts] = useState<EsimProduct[]>([]);
  const [orders, setOrders] = useState<UserOrder[]>([]);
  const [profiles, setProfiles] = useState<UserEsimProfile[]>([]);
  const [country, setCountry] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    setErr(null);
    try {
      const [catalog, account] = await Promise.all([
        marketplaceProducts(),
        marketplaceAccount(),
      ]);
      setProducts(catalog.products);
      setOrders(account.orders);
      setProfiles(account.profiles);
    } catch (e) {
      setErr(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  const countries = useMemo(
    () => Array.from(new Set(products.map((p) => p.country))).sort(),
    [products],
  );
  const shown = country ? products.filter((p) => p.country === country) : products;
  const activeProfiles = profiles.filter((p) => profileStatus(p) === "active");

  async function buy(product: EsimProduct) {
    setBusyId(product.id);
    setErr(null);
    setSaved(null);
    try {
      const result = await marketplacePurchase(product.id);
      setOrders((prev) => [result.order, ...prev]);
      setProfiles((prev) => [result.profile, ...prev]);
      setSaved(`${product.plan_name} for ${product.country} is active`);
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>eSIM Shop</h1>
          <p className="page-sub">
            Browse travel data plans, activate one immediately, and review past
            purchases from the same account.
          </p>
        </div>
      </header>

      {err && <div className="error">{err}</div>}
      {saved && <div className="success">{saved}</div>}

      <div className="shop-summary">
        <div>
          <span>Active eSIMs</span>
          <b>{activeProfiles.length}</b>
        </div>
        <div>
          <span>Past purchases</span>
          <b>{orders.length}</b>
        </div>
        <div>
          <span>Available plans</span>
          <b>{products.length}</b>
        </div>
      </div>

      <Section title="Available plans" hint="purchase creates an order and active eSIM profile">
        <div className="shop-toolbar">
          <select
            className="text-input"
            value={country}
            onChange={(e) => setCountry(e.target.value)}
            aria-label="Filter by destination"
          >
            <option value="">all destinations</option>
            {countries.map((c) => (
              <option value={c} key={c}>{c}</option>
            ))}
          </select>
          <span>{loading ? "loading plans..." : `${shown.length} plan${shown.length === 1 ? "" : "s"}`}</span>
        </div>

        <div className="product-grid">
          {shown.map((product) => (
            <article className="product-card" key={product.id}>
              <div className="product-head">
                <div>
                  <span>{product.country}</span>
                  <h2>{product.plan_name}</h2>
                </div>
                <Pill tone="ok">instant</Pill>
              </div>
              <div className="product-metrics">
                <div>
                  <b>{formatMb(product.data_limit_mb)}</b>
                  <span>data</span>
                </div>
                <div>
                  <b>{product.duration_days} days</b>
                  <span>validity</span>
                </div>
              </div>
              <div className="product-foot">
                <strong>{money(product.price, product.currency)}</strong>
                <button
                  className="btn primary"
                  disabled={busyId === product.id}
                  onClick={() => buy(product)}
                >
                  {busyId === product.id ? "Activating..." : "Buy"}
                </button>
              </div>
            </article>
          ))}
        </div>
      </Section>

      <div className="grid-2 shop-account-grid">
        <Section title="My eSIMs" hint="current profiles on this account">
          <div className="profile-list">
            {profiles.map((profile) => (
              <ProfileRow profile={profile} key={profile.id} />
            ))}
            {profiles.length === 0 && <div className="chart-empty">no eSIMs yet</div>}
          </div>
        </Section>

        <Section title="Purchase history" hint="orders created from checkout">
          <div className="table-wrap">
            <table className="compact">
              <thead>
                <tr>
                  <th>Plan</th>
                  <th>Status</th>
                  <th>Price</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                {orders.map((order) => (
                  <tr key={order.id}>
                    <td>{order.plan_name}</td>
                    <td><Pill tone={order.payment_status === "paid" ? "ok" : "warn"}>{order.payment_status}</Pill></td>
                    <td>{money(order.price, order.currency)}</td>
                    <td>{formatDate(order.created_at)}</td>
                  </tr>
                ))}
                {orders.length === 0 && (
                  <tr>
                    <td colSpan={4} style={{ textAlign: "center", color: "#9099aa" }}>
                      no purchases yet
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Section>
      </div>
    </div>
  );
}

function ProfileRow({ profile }: { profile: UserEsimProfile }) {
  const status = profileStatus(profile);
  return (
    <div className="profile-row">
      <div>
        <b>{profile.country}</b>
        <span>{profile.plan_name} · ICCID {profile.iccid}</span>
      </div>
      <div className="usage-meter">
        <span style={{ width: `${usagePercent(profile)}%` }} />
      </div>
      <div className="profile-row-meta">
        <Pill tone={status === "active" ? "ok" : "neutral"}>
          {status}
        </Pill>
        <span>{formatMb(profile.data_remaining_mb)} left</span>
        <span>{profile.expired_at ? `${expiryLabel(profile)} ${formatDate(profile.expired_at)}` : "no expiry"}</span>
      </div>
    </div>
  );
}

function formatMb(value: number): string {
  if (value >= 1000) return `${Number((value / 1000).toFixed(1))}GB`;
  return `${value}MB`;
}

function money(value: number, currency: string): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
  }).format(value);
}

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString();
}

function usagePercent(profile: UserEsimProfile): number {
  if (profile.data_limit_mb <= 0) return 0;
  return Math.min(100, Math.max(0, (profile.data_used_mb / profile.data_limit_mb) * 100));
}

function profileStatus(profile: UserEsimProfile): UserEsimProfile["activation_status"] {
  if (!profile.expired_at) return profile.activation_status;
  const expiredAt = new Date(profile.expired_at);
  if (!Number.isNaN(expiredAt.getTime()) && expiredAt.getTime() <= Date.now()) {
    return "expired";
  }
  return profile.activation_status;
}

function expiryLabel(profile: UserEsimProfile): string {
  return profileStatus(profile) === "expired" ? "expired" : "expires";
}
