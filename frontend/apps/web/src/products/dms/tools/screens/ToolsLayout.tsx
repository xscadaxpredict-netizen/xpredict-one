import { Navigate, Outlet, useLocation } from "react-router-dom";

export function ToolsLayout() {
  const location = useLocation();

  if (location.pathname.endsWith("/tools") || location.pathname.endsWith("/tools/")) {
    return <Navigate to="marketing" replace />;
  }

  return <Outlet />;
}
