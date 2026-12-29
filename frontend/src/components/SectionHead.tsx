import type { ReactNode } from "react";
import { Ico, type IcoKey } from "./Ico";

/** Card heading: a small quiet icon, title, one line of explanation. */
export function SectionHead({ icon, title, sub, badge }: {
  icon: IcoKey; title: string; sub?: string; badge?: ReactNode;
}) {
  return (
    <div className="sec-head">
      <div className="sec-ico"><Ico k={icon} /></div>
      <div className="sec-head-text">
        <h2 className="sec-title">{title}</h2>
        {sub && <p className="sec-desc">{sub}</p>}
      </div>
      {badge}
    </div>
  );
}
