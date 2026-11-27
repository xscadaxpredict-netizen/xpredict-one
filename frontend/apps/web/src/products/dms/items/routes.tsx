import { Navigate, Route, Routes } from "react-router-dom";

import { ItemsScreen } from "./ItemsScreen";
import { ItemFormScreen } from "./ItemFormScreen";

/**
 * DMS -> Items (2026-11-27): the list, an item beside it at `items/<id>`, and
 * New / Edit on their own page. `new` is a fixed segment, so it wins over
 * `:itemId`.
 */
export default function ItemsRoutes() {
  return (
    <Routes>
      <Route index element={<ItemsScreen />} />
      <Route path="new" element={<ItemFormScreen />} />
      <Route path=":itemId/edit" element={<ItemFormScreen />} />
      <Route path=":itemId" element={<ItemsScreen />} />
      <Route path="*" element={<Navigate to="" replace />} />
    </Routes>
  );
}
