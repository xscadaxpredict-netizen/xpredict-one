import { Navigate, Outlet, useLocation } from "react-router-dom";

export function TechSupportLayout() {
  const location = useLocation();

  if (location.pathname.endsWith("/tech-support") || location.pathname.endsWith("/tech-support/")) {
    return <Navigate to="manuals" replace />;
  }

  return <Outlet />;
}
