import { Link } from "react-router-dom";

interface BrandProps {
  caption?: string;
  to?: string;
}

export function Brand({ caption = "Campus water portal", to = "/" }: BrandProps) {
  return (
    <Link className="sidebar-brand" to={to}>
      <span className="brand-mark" aria-hidden="true">
        CW
      </span>
      <span>
        <span className="brand-name">Campus Water</span>
        <span className="brand-caption">{caption}</span>
      </span>
    </Link>
  );
}
