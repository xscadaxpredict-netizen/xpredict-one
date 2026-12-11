import { MinusIcon, PlusIcon, ShoppingCartIcon, Trash2Icon } from "lucide-react";
import { listPageStyles as listStyles } from "@xpredict/ui";

import type { Item } from "../../dms/items/api/items";
import { rupees } from "../../dms/items/itemWords";
import styles from "../Ecommerce.module.css";

export interface CartEntry {
  item: Item;
  qty: number;
}

interface OrderCartCardProps {
  cart: CartEntry[];
  notes: string;
  onNotesChange: (notes: string) => void;
  onUpdateQty: (itemId: string, delta: number) => void;
  onPlaceOrder: () => void;
  isPlacing: boolean;
  errorMessage: string | null;
  placedPoNumber: string | null;
}

export function OrderCartCard({
  cart,
  notes,
  onNotesChange,
  onUpdateQty,
  onPlaceOrder,
  isPlacing,
  errorMessage,
  placedPoNumber,
}: OrderCartCardProps) {
  const cartCount = cart.reduce((sum, c) => sum + c.qty, 0);
  const subtotal = cart.reduce((sum, c) => sum + c.item.base_price * c.qty, 0);
  const gst = cart.reduce(
    (sum, c) => sum + c.item.base_price * c.qty * ((c.item.gst_rate ?? 18) / 100),
    0,
  );
  const total = subtotal + gst;

  return (
    <aside className={styles.cartCard} aria-label="Order Cart">
      <div className={styles.cartHeader}>
        <ShoppingCartIcon size={18} />
        <span>Order Cart</span>
        {cartCount > 0 && (
          <span className={styles.accordionCount} style={{ marginLeft: "auto" }}>
            {cartCount} {cartCount === 1 ? "item" : "items"}
          </span>
        )}
      </div>

      {placedPoNumber && (
        <div
          style={{
            padding: "10px 12px",
            borderRadius: "var(--radius-md)",
            background: "#dcfce7",
            color: "#166534",
            fontSize: "0.85rem",
            fontWeight: 600,
          }}
        >
          Order {placedPoNumber} placed!
        </div>
      )}

      {errorMessage && (
        <div
          style={{
            padding: "10px 12px",
            borderRadius: "var(--radius-md)",
            background: "#fef2f2",
            border: "1px solid #fecaca",
            color: "#b91c1c",
            fontSize: "0.85rem",
          }}
        >
          {errorMessage}
        </div>
      )}

      {cart.length === 0 ? (
        <div className={styles.cartEmpty}>Your cart is empty.</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
          {cart.map(({ item, qty }) => (
            <div key={item.id} className={styles.cartLine}>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: "0.85rem", fontWeight: 600 }}>{item.name}</div>
                <div style={{ fontSize: "0.75rem", color: "var(--color-text-3)" }}>
                  {rupees(item.base_price)} × {qty}
                </div>
              </div>
              <div className={styles.qtyControls}>
                <button
                  type="button"
                  className={styles.qtyBtn}
                  aria-label={`Decrease ${item.name}`}
                  onClick={() => onUpdateQty(item.id, -1)}
                >
                  <MinusIcon size={12} />
                </button>
                <span style={{ fontSize: "0.85rem", minWidth: "18px", textAlign: "center" }}>
                  {qty}
                </span>
                <button
                  type="button"
                  className={styles.qtyBtn}
                  aria-label={`Increase ${item.name}`}
                  onClick={() => onUpdateQty(item.id, 1)}
                >
                  <PlusIcon size={12} />
                </button>
                <button
                  type="button"
                  className={styles.qtyBtn}
                  aria-label={`Remove ${item.name}`}
                  onClick={() => onUpdateQty(item.id, -qty)}
                >
                  <Trash2Icon size={12} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {cart.length > 0 && (
        <div>
          <label
            htmlFor="ecommerce-order-notes"
            style={{
              display: "block",
              fontSize: "0.75rem",
              fontWeight: 600,
              color: "var(--color-text-2)",
              marginBottom: "4px",
            }}
          >
            Delivery / Order Notes
          </label>
          <textarea
            id="ecommerce-order-notes"
            rows={2}
            value={notes}
            onChange={(e) => onNotesChange(e.target.value)}
            placeholder="Optional delivery instructions..."
            style={{
              width: "100%",
              padding: "6px 8px",
              border: "1px solid var(--color-border-strong)",
              borderRadius: "var(--radius-sm)",
              font: "inherit",
              fontSize: "0.8rem",
              resize: "vertical",
            }}
          />
        </div>
      )}

      <div
        style={{
          fontSize: "0.85rem",
          color: "var(--color-text-2)",
          display: "flex",
          justifyContent: "space-between",
        }}
      >
        <span>Subtotal</span>
        <span>{rupees(subtotal)}</span>
      </div>
      <div
        style={{
          fontSize: "0.85rem",
          color: "var(--color-text-2)",
          display: "flex",
          justifyContent: "space-between",
        }}
      >
        <span>GST</span>
        <span>{rupees(gst)}</span>
      </div>
      <div className={styles.totalRow}>
        <span>Total:</span>
        <span>{rupees(total)}</span>
      </div>

      <button
        type="button"
        className={listStyles.primaryButton}
        disabled={cart.length === 0 || isPlacing}
        style={{ width: "100%", justifyContent: "center" }}
        onClick={onPlaceOrder}
      >
        {isPlacing ? "Placing Order..." : "Place Order"}
      </button>
    </aside>
  );
}
