import { useMemo, useState } from "react";
import { PlusIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, ListFilter, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { usePageSearch } from "../../../stores/pageSearchStore";
import type { Item } from "../../dms/items/api/items";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { dmsAccess } from "../../../shared/appContext";
import { ItemFormDialog } from "../components/ItemFormDialog";
import { OrderCartCard, type CartEntry } from "../components/OrderCartCard";
import { ProductCard } from "../components/ProductCard";
import { usePlaceStoreOrder, useStoreCatalog } from "../hooks/useEcommerce";
import styles from "../Ecommerce.module.css";

export function CatalogScreen() {
  const { membership } = useShellContext();
  // Open to everybody in E-commerce until it has its own permissions (the owner, 2026-12-16).
  const access = dmsAccess(membership);
  const { data: items = [], isPending, isError, error, refetch } = useStoreCatalog();
  const placeOrder = usePlaceStoreOrder();
  const query = usePageSearch((state) => state.query);

  const [groupFilter, setGroupFilter] = useState("all");
  const [cart, setCart] = useState<CartEntry[]>([]);
  const [notes, setNotes] = useState("");
  const [placedPoNumber, setPlacedPoNumber] = useState<string | null>(null);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);
  const [formState, setFormState] = useState<{ open: boolean; existing?: Item }>({ open: false });

  const canCreate = access.can("dms.item.create");
  const canUpdate = access.can("dms.item.update");

  const filterOptions = useMemo(() => {
    const groups = Array.from(
      new Set(items.map((i) => i.territory_name).filter(Boolean)),
    ).sort();
    return [
      { value: "all", label: "All products" },
      ...groups.map((g) => ({ value: g, label: g })),
    ];
  }, [items]);

  const q = query.trim().toLowerCase();
  const shown = items.filter((item) => {
    if (groupFilter !== "all" && item.territory_name !== groupFilter) return false;
    if (!q) return true;
    return [item.name, item.item_code, item.hsn, item.sales_description].some((p) =>
      p?.toLowerCase().includes(q),
    );
  });

  const addToCart = (item: Item) => {
    setPlacedPoNumber(null);
    setCheckoutError(null);
    setCart((prev) => {
      const found = prev.find((c) => c.item.id === item.id);
      if (found) {
        return prev.map((c) => (c.item.id === item.id ? { ...c, qty: c.qty + 1 } : c));
      }
      return [...prev, { item, qty: 1 }];
    });
  };

  const updateQty = (itemId: string, delta: number) => {
    setCheckoutError(null);
    setCart((prev) =>
      prev
        .map((c) => (c.item.id === itemId ? { ...c, qty: c.qty + delta } : c))
        .filter((c) => c.qty > 0),
    );
  };

  const handlePlaceOrder = () => {
    if (cart.length === 0) return;
    setCheckoutError(null);
    placeOrder.mutate(
      {
        items: cart.map((c) => ({ product_id: c.item.id, quantity: c.qty })),
        notes,
      },
      {
        onSuccess: (po) => {
          setPlacedPoNumber(po.po_no);
          setCart([]);
          setNotes("");
        },
        onError: (err) => {
          setCheckoutError(apiErrorMessage(err, "Could not place order."));
        },
      },
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Store Catalog</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="store-catalog-filter"
          value={groupFilter}
          options={filterOptions}
          onChange={setGroupFilter}
        />
        <span className={listStyles.count} aria-live="polite">
          {shown.length === 1 ? "1 product" : `${String(shown.length)} products`}
        </span>
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view items but not add them."}
          onClick={() => {
            if (canCreate) setFormState({ open: true, existing: undefined });
          }}
        >
          <PlusIcon size={15} />
          Add Item
        </button>
      </div>

      {isError && (
        <ErrorState
          title="Could not load products"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      <div className={styles.checkoutLayout}>
        <div>
          {isPending ? (
            <div className={listStyles.empty}>
              <p>Loading products…</p>
            </div>
          ) : shown.length === 0 ? (
            <div className={listStyles.empty}>
              <h2>{query ? "No matching products" : "No products yet"}</h2>
              <p>
                {query
                  ? `Nothing matched "${query}".`
                  : "Click Add Item to create a goods item and display it in the store."}
              </p>
            </div>
          ) : (
            <div className={styles.grid}>
              {shown.map((item) => {
                const inCart = cart.find((c) => c.item.id === item.id);
                return (
                  <ProductCard
                    key={item.id}
                    item={item}
                    cartQty={inCart?.qty ?? 0}
                    canUpdate={canUpdate}
                    onAddToCart={addToCart}
                    onUpdateQty={updateQty}
                    onEdit={(selectedItem) => setFormState({ open: true, existing: selectedItem })}
                  />
                );
              })}
            </div>
          )}
        </div>

        <OrderCartCard
          cart={cart}
          notes={notes}
          onNotesChange={setNotes}
          onUpdateQty={updateQty}
          onPlaceOrder={handlePlaceOrder}
          isPlacing={placeOrder.isPending}
          errorMessage={checkoutError}
          placedPoNumber={placedPoNumber}
        />
      </div>

      {formState.open && (
        <ItemFormDialog
          existing={formState.existing}
          onClose={() => setFormState({ open: false })}
          onSaved={() => {
            setFormState({ open: false });
            void refetch();
          }}
        />
      )}
    </div>
  );
}
