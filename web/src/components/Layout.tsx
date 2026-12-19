import { NavLink, Outlet } from "react-router";

import { auth } from "../lib/auth";

const links = [
  ["/executions", "Executions"],
  ["/schedules", "Schedules"],
  ["/functions", "Functions"],
  ["/projects", "Projects"],
  ["/mesh", "Mesh"],
  ["/settings", "Settings"],
] as const;

export function Layout() {
  return (
    <div className="shell">
      <nav className="sidebar">
        <div className="brand">dxforge</div>
        {links.map(([to, label]) => (
          <NavLink key={to} to={to}>
            {label}
          </NavLink>
        ))}
        <button className="link signout" onClick={() => auth.clear()}>
          Sign out
        </button>
      </nav>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
