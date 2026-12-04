import { useEffect, useRef, useState } from "react";
import { api, type User } from "./api";
import Admin from "./Admin";
import Auth from "./Auth";
import Chat from "./Chat";
import Forge from "./Forge";
import Library from "./Library";
import QuestEditor from "./QuestEditor";
import { Empty, Spinner } from "./ui";

function useRoute() {
  const [h, setH] = useState(location.hash.slice(1) || "/forge");
  useEffect(() => { const f = () => setH(location.hash.slice(1) || "/forge"); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  const [, section = "forge", id] = h.split("/");
  return { section, id };
}
const LINKS = [["forge", "Forge"], ["library", "Library"], ["chat", "Assistant"]] as const;
const ADMIN_LINK = ["admin", "Admin"] as const;
const forgetLocalChat = () => { try { localStorage.removeItem("qf.session"); } catch { /* storage unavailable */ } };

export default function App() {
  const { section, id } = useRoute();
  const main = useRef<HTMLElement>(null);
  const [me, setMe] = useState<User | null | undefined>(undefined); // undefined = still checking
  useEffect(() => {
    api.me().then(setMe, () => setMe(null));
    const out = () => { forgetLocalChat(); setMe(null); };
    window.addEventListener("qf:unauth", out); // any 401 ends the session in the UI
    return () => window.removeEventListener("qf:unauth", out);
  }, []);
  useEffect(() => { main.current?.focus(); }, [section, id, me]); // move focus on navigation for screen readers
  const signOut = async () => { await api.logout().catch(() => undefined); forgetLocalChat(); setMe(null); location.hash = "#/forge"; };
  const qid = Number(id);

  return (
    <>
      <a className="skip" href="#/" onClick={(e) => { e.preventDefault(); main.current?.focus(); }}>Skip to content</a>
      <header>
        <h1>Quest<b>Forge</b></h1>
        {me && <>
          <nav aria-label="Main">{(me.is_admin ? [...LINKS, ADMIN_LINK] : LINKS).map(([s, t]) => <a key={s} href={`#/${s}`} aria-current={section === s ? "page" : undefined}>{t}</a>)}</nav>
          <span className="meta">{me.email} <button type="button" className="btn ghost sm" onClick={() => void signOut()}>Sign out</button></span>
        </>}
      </header>
      <main ref={main} tabIndex={-1}>
        {me === undefined ? <Spinner label="Loading…" /> : me === null ? <Auth onSignedIn={setMe} /> :
          section === "library" && id ? (Number.isInteger(qid) && qid > 0 ? <QuestEditor key={qid} id={qid} /> : <Empty>That quest link is not valid. <a href="#/library">Back to library</a></Empty>)
          : section === "library" ? <Library /> : section === "chat" ? <Chat /> : section === "admin" ? (me.is_admin ? <Admin /> : <Empty>Administrators only.</Empty>) : <Forge />}
      </main>
    </>
  );
}
