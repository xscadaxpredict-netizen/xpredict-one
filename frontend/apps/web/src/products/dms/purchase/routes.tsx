import { Navigate, Route, Routes } from "react-router-dom";

import { PurchaseOrdersScreen } from "./screens/PurchaseOrdersScreen";
import { PurchaseOrderFormScreen } from "./screens/PurchaseOrderFormScreen";

export default function PurchaseRoutes() {
  return (
    <Routes>
      <Route index element={<Navigate to="orders" replace />} />
      <Route path="orders" element={<PurchaseOrdersScreen />} />
      <Route path="orders/new" element={<PurchaseOrderFormScreen />} />
      <Route path="orders/:poId" element={<PurchaseOrdersScreen />} />
      <Route path="orders/:poId/edit" element={<PurchaseOrderFormScreen />} />
      <Route path="*" element={<Navigate to="orders" replace />} />
    </Routes>
  );
}
