import type { ReactNode } from "react";

/** Page name and one line about it, with badges or buttons on the right. */
export function PageHeader({ title, sub, children }: { title: string; sub: string; children?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        <h1 className="pg-title">{title}</h1>
        <p className="pg-sub">{sub}</p>
      </div>
      {children && <div className="page-actions">{children}</div>}
    </header>
  );
}
