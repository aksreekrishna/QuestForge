import { type FormEvent, useState } from "react";
import { api, type User } from "./api";
import { ErrorBanner } from "./ui";

export default function Auth({ onSignedIn }: { onSignedIn: (u: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const register = mode === "register";

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try { onSignedIn(await (register ? api.register : api.login)({ email, password })); }
    catch (err) { setError(err); setBusy(false); }
  }

  return (
    <form onSubmit={submit} aria-labelledby="auth-h" style={{ maxWidth: 420, margin: "0 auto" }}>
      <h2 id="auth-h">{register ? "Create your account" : "Sign in"}</h2>
      <p className="meta">Your quests and chats are private to your account.</p>
      <label htmlFor="email">Email</label>
      <input id="email" type="email" autoComplete="email" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} />
      <label htmlFor="password">Password{register ? " (at least 10 characters)" : ""}</label>
      <input id="password" type="password" required minLength={register ? 10 : 1} maxLength={128} value={password}
        autoComplete={register ? "new-password" : "current-password"} onChange={(e) => setPassword(e.target.value)} />
      <ErrorBanner error={error} />
      <p className="row">
        <button className="btn" disabled={busy}>{busy ? "Please wait…" : register ? "Create account" : "Sign in"}</button>
        <button type="button" className="btn ghost" onClick={() => { setMode(register ? "login" : "register"); setError(null); }}>
          {register ? "I already have an account" : "Create an account"}
        </button>
      </p>
    </form>
  );
}
