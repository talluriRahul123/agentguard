import { useEffect, useState } from "react";
import Compare from "./components/Compare.jsx";
import Dashboard from "./components/Dashboard.jsx";
import Models from "./components/Models.jsx";
import RunView from "./components/RunView.jsx";
import Security from "./components/Security.jsx";
import Suites from "./components/Suites.jsx";

const NAV = [["/", "Dashboard"], ["/suites", "Suites"], ["/compare", "Compare"], ["/security", "Security"], ["/models", "Models"]];
const parse = () => (window.location.hash.replace(/^#/, "") || "/");

export default function App() {
  const [path, setPath] = useState(parse());
  useEffect(() => {
    const on = () => setPath(parse());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go = (p) => { window.location.hash = p; };

  const [, root, id] = path.split("/");
  let page;
  if (root === "runs" && id) page = <RunView key={id} id={id} go={go} />;
  else if (root === "suites") page = <Suites id={id} go={go} />;
  else if (root === "compare") page = <Compare />;
  else if (root === "security") page = <Security go={go} />;
  else if (root === "models") page = <Models />;
  else page = <Dashboard go={go} />;

  const active = root ? `/${root === "runs" ? "" : root}` : "/";
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">AgentGuard</a>
        <nav aria-label="Main">
          {NAV.map(([p, label]) => <a key={p} href={`#${p}`} aria-current={active === p ? "page" : undefined}>{label}</a>)}
        </nav>
      </header>
      <main>{page}</main>
    </>
  );
}
