import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router-dom";

export type NavItem = { label: string; onClick?: () => void; to?: string; mint?: boolean };

function Item({ item, style, hideOnMobile }: { item?: NavItem; style: CSSProperties; hideOnMobile?: boolean }) {
  if (!item) return null;
  const cls = `lab-item lab-link${item.mint ? " mint" : ""}${hideOnMobile ? " lab-hide-m" : ""}`;
  if (item.to) {
    return (
      <Link className={cls} style={style} to={item.to}>
        {item.label}
      </Link>
    );
  }
  return (
    <button type="button" className={cls} style={style} onClick={item.onClick}>
      {item.label}
    </button>
  );
}

type ChromeProps = {
  /** Outer left, inner left, inner right, outer right: the four links round the logo. */
  nav: [NavItem?, NavItem?, NavItem?, NavItem?];
  /** Left, centre and right notes along the bottom. */
  foot: [string, string, string];
  children?: ReactNode;
};

/** The fixed links round the edge of a gallery screen. */
export default function Chrome({ nav, foot, children }: ChromeProps) {
  return (
    <>
      <Item item={nav[0]} style={{ left: "31.1%", top: "1.7%" }} hideOnMobile />
      <Item item={nav[1]} style={{ left: "37.5%", top: "4.5%" }} />
      <Link to="/" className="lab-item lab-logo" aria-label="Cricreel, all matches">
        <svg viewBox="0 0 40 46" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
          <path d="M12 12v30M20 12v30M28 12v30" />
          <path d="M10.5 9.5h8M21.5 9.5h8" />
          <circle cx="20" cy="4" r="2.4" />
        </svg>
        <span>CRL</span>
      </Link>
      <Item item={nav[2]} style={{ left: "61.6%", top: "4.5%" }} />
      <Item item={nav[3]} style={{ left: "66.4%", top: "1.7%" }} hideOnMobile />

      <span className="lab-item lab-hide-m" style={{ left: "29.1%", bottom: "2.1%" }}>{foot[0]}</span>
      <span className="lab-item" style={{ left: "50%", bottom: "2.1%", transform: "translateX(-50%)" }}>{foot[1]}</span>
      <span className="lab-item lab-hide-m" style={{ left: "68.8%", bottom: "2.1%" }}>{foot[2]}</span>
      {children}
    </>
  );
}
