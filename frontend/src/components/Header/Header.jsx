import { Link, useLocation } from "react-router-dom";

import Icon from "../Icon/Icon";
import { findNavItem, STAGE_COUNT, pad2 } from "../../layouts/nav";

export default function Header() {
    const { pathname } = useLocation();
    const current = findNavItem(pathname);
    const detail = pathname.startsWith("/impact/") ? decodeURIComponent(pathname.split("/")[2] || "") : null;

    return (
        <header className="topbar">
            <nav className="crumbs" aria-label="Breadcrumb">
                <span className="crumbs-root">{current.group}</span>
                <Icon name="chevron-right" size={14} />
                {detail ? (
                    <>
                        <Link to={current.path} className="crumbs-root">{current.title}</Link>
                        <Icon name="chevron-right" size={14} />
                        <span className="crumbs-current truncate mono">{detail}</span>
                    </>
                ) : (
                    <span className="crumbs-current truncate">{current.title}</span>
                )}
            </nav>

            {current.stage && (
                <span className="stage-count">
                    Stage {pad2(current.stage)} of {pad2(STAGE_COUNT)}
                </span>
            )}

            <span className="topbar-spacer" />

            {pathname !== "/upload" && (
                <Link to="/upload" className="btn btn-primary btn-sm">
                    <Icon name="plus" size={16} />
                    New analysis
                </Link>
            )}
        </header>
    );
}
