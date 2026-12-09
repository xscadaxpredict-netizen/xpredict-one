import { Navigate, Route, Routes } from "react-router-dom";

import { CommissioningDocumentsScreen } from "./CommissioningDocumentsScreen";

export default function InstallationRoutes() {
  return (
    <Routes>
      <Route index element={<Navigate to="commissioning-documents" replace />} />
      <Route path="commissioning-documents" element={<CommissioningDocumentsScreen />} />
      <Route path="*" element={<Navigate to="commissioning-documents" replace />} />
    </Routes>
  );
}
