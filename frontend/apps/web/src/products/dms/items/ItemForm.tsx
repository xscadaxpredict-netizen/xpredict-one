/**
 * THE ITEM FORM -- New Item / Edit Item, laid out as Zoho's (the owner,
 * 2026-11-27):
 *
 *   the item              name, code (optional), goods/service, unit, HSN/SAC, image
 *   ☑ Sales information   selling price, tax, sales description
 *   ☐ Purchase information cost price, purchase description
 *
 * WHERE IT IS FILED (R3, the owner 2026-12-18): the OWNER's New Item has a
 * Territory (default the organisation); anybody else's goes where they work.
 * An organisation item has "Shared with every territory" -- ticked by default
 * on New Item, since most organisation items are meant for every dealer.
 *
 * NO STOCK IN DMS (the owner, 2026-12-18): "Track inventory" left DMS -- stock is
 * the Inventory app's (Q149). IN THE INVENTORY APP (2026-12-22) the form has a
 * fourth card, ☐ Track inventory: goods only (services and AMCs are never
 * stocked); ticked, it asks the opening stock (whole number, fixed once saved),
 * the reorder level and the cost price the stock is valued at.
 *
 * ONE FORM, TWO FRAMES (the owner, 2026-12-02): `variant="page"` is DMS ->
 * Items' own page (`ItemFormScreen`); `variant="dialog"` is the same form in
 * `ItemFormDialog`, opened by "+ Add new item" on a quote line so nobody
 * leaves a half-written quote.
 *
 * Each section is switched on or off by its tick; at least one is on, and a
 * section that is on needs its price. Only an item with sales information is
 * offered on quotes. The item is filed where its creator works.
 */

import { useRef, useState, type FormEvent } from "react";
import { ArrowLeftIcon } from "lucide-react";
import { asProblem, KIND_LABEL, useTerritories } from "@xpredict/api-client";
import { formDialogStyles as dialog, formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import {
  isInventoryRoute,
  isSmsRoute,
  useServiceAccess,
} from "../../../shared/appContext";
import type { Item, ItemInput, ItemType } from "./api/items";
import { useCreateItem, useUpdateItem } from "./hooks/useItems";
import { GST_RATES, UNITS, rupees, taxCodeName } from "./itemWords";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import styles from "./Items.module.css";

type Errors = Partial<
  Record<
    | "name"
    | "item_code"
    | "unit"
    | "base_price"
    | "cost_price"
    | "opening_stock"
    | "reorder_point"
    | "sections"
    | "form",
    string
  >
>;

const EMPTY: ItemInput = {
  name: "",
  item_code: "",
  item_type: "GOODS",
  unit: "nos",
  hsn: "",
  image: null,
  is_sellable: true,
  base_price: "",
  gst_rate: "18",
  sales_description: "",
  is_purchasable: false,
  cost_price: "",
  purchase_description: "",
  track_inventory: false,
  opening_stock: "",
  reorder_point: "",
};

function inputOf(item: Item): ItemInput {
  return {
    name: item.name,
    item_code: item.item_code ?? "",
    item_type: item.item_type,
    unit: item.unit,
    hsn: item.hsn ?? "",
    image: null,
    is_sellable: Boolean(item.is_sellable),
    base_price: String(Number(item.base_price)),
    gst_rate: String(Number(item.gst_rate)),
    sales_description: item.sales_description ?? "",
    is_purchasable: Boolean(item.is_purchasable),
    cost_price:
      item.cost_price === null || item.cost_price === undefined
        ? ""
        : String(Number(item.cost_price)),
    purchase_description: item.purchase_description ?? "",
    track_inventory: item.track_inventory,
    opening_stock:
      item.opening_stock === null ? "" : String(Number(item.opening_stock)),
    reorder_point:
      item.reorder_point === null ? "" : String(Number(item.reorder_point)),
  };
}

/** Empty, or a whole number of 0 or more (stock is counted in whole units). */
function isWholeOrEmpty(value: string | undefined): boolean {
  return !value || value.trim() === "" || /^\d+$/.test(value.trim());
}

/** A number of 0 or more (not empty). */
function isPrice(value: string): boolean {
  return (
    value.trim() !== "" && !Number.isNaN(Number(value)) && Number(value) >= 0
  );
}

export function ItemForm({
  existing,
  onCancel,
  onSaved,
  initialName = "",
  variant = "page",
}: {
  existing: Item | undefined;
  onCancel: () => void;
  onSaved: (saved: Item) => void;
  /** A new item's name to start with (what was typed in a quote line's picker). */
  initialName?: string;
  /** The page's frame (back arrow, fixed footer) or a dialog's (title bar, close). */
  variant?: "page" | "dialog";
}) {
  const formId = variant === "dialog" ? "item-form-dialog" : "item-form";
  const access = useServiceAccess();
  const { membership } = useShellContext();
  const allowed = access.can(existing ? "dms.item.update" : "dms.item.create");
  const [values, setValues] = useState<ItemInput>(
    existing ? inputOf(existing) : { ...EMPTY, name: initialName },
  );
  const [removeImage, setRemoveImage] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const create = useCreateItem();
  const update = useUpdateItem();
  const saving = create.isPending || update.isPending;
  const taxCode = taxCodeName(values.item_type);
  // R3: where a NEW item is filed -- the owner chooses ("" = the organisation).
  const isOwner = membership.role === "owner";
  const territories = useTerritories({ enabled: isOwner && !existing });
  const rootId = territories.data?.find((t) => t.is_root)?.id ?? null;
  // Where the open app runs, as the server asks: SMS's own territories in SMS.
  // Accounts, E-commerce and Inventory still file items where DMS runs.
  const itsApp = isSmsRoute() ? "sms" : "dms";
  const places = (territories.data ?? []).filter(
    (t) => !t.is_root && t.apps.some((app) => app.code === itsApp),
  );
  const [territory, setTerritory] = useState("");
  // An organisation item: the owner's at the organisation, or anybody whose one
  // place is the organisation (its box carries the organisation's name).
  const atOrganisation = existing
    ? existing.territory_name === membership.org_name && !existing.unit_id
    : isOwner
      ? territory === "" || territory === rootId
      : membership.territory?.name === membership.org_name;
  const [shared, setShared] = useState(existing ? existing.shared : true);
  // A tracked item stays goods, and its tracking stays on.
  const trackedAlready = Boolean(existing?.track_inventory);
  const isService = values.item_type === "SERVICE";
  // Stock is the Inventory app's: only there does the form show or send it.
  const showStock = isInventoryRoute();
  const tracking = showStock && Boolean(values.track_inventory);

  const set = <K extends keyof ItemInput>(key: K, value: ItemInput[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({
      ...current,
      [key]: undefined,
      sections: undefined,
      form: undefined,
    }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!values.name.trim()) found.name = "An item needs a name.";
    if (!isService && !values.unit) found.unit = "Goods need a unit.";
    if (!values.is_sellable && !values.is_purchasable) {
      found.sections = "Tick Sales information, Purchase information, or both.";
    }
    if (values.is_sellable && !isPrice(values.base_price))
      found.base_price = "Give the selling price, 0 or more.";
    if (values.is_purchasable && !isPrice(values.cost_price))
      found.cost_price = "Give the cost price, 0 or more.";
    if (tracking && !isPrice(values.cost_price))
      found.cost_price = "Give the cost price: stock is valued at it.";
    if (tracking && !trackedAlready && !isWholeOrEmpty(values.opening_stock))
      found.opening_stock = "Give the opening stock as a whole number, 0 or more.";
    if (tracking && !isWholeOrEmpty(values.reorder_point))
      found.reorder_point = "Give the reorder level as a whole number, 0 or more.";
    if (Object.keys(found).length > 0) {
      setErrors(found);
      return;
    }
    // A price box left empty is not sent (the server keeps what it has).
    // Stock only from the Inventory app (DMS sends none); a fixed opening stock is never resent.
    const { track_inventory, opening_stock, reorder_point, ...rest } = values;
    const stockFields: Partial<ItemInput> = showStock
      ? {
          track_inventory: Boolean(track_inventory),
          ...(tracking && !trackedAlready && opening_stock?.trim()
            ? { opening_stock: opening_stock.trim() }
            : {}),
          ...(tracking ? { reorder_point: reorder_point?.trim() ?? "" } : {}),
        }
      : {};
    const input: Partial<ItemInput> = {
      ...rest,
      ...stockFields,
      base_price: values.base_price.trim() || undefined,
      cost_price: values.cost_price.trim() || undefined,
      remove_image: removeImage && !values.image ? true : undefined,
      // R3: sharing only on an organisation item; the territory on New only.
      shared: atOrganisation ? shared : undefined,
      territory: !existing && isOwner && territory ? territory : undefined,
    };
    const onError = (err: unknown) => {
      if (asProblem(err).code === "item_code_taken") {
        setErrors({ item_code: apiErrorMessage(err, "That code is taken.") });
        return;
      }
      if (asProblem(err).code === "item_name_taken") {
        setErrors({ name: apiErrorMessage(err, "That name is taken.") });
        return;
      }
      setErrors({
        form: apiErrorMessage(err, "The item was not saved. Please try again."),
      });
      requestAnimationFrame(() =>
        bannerRef.current?.scrollIntoView({ block: "start" }),
      );
    };
    if (existing)
      update.mutate(
        { itemId: existing.id, input },
        { onSuccess: onSaved, onError },
      );
    else create.mutate(input as ItemInput, { onSuccess: onSaved, onError });
  };

  const fieldError = (key: keyof Errors) =>
    errors[key] ? (
      <p id={`item-${key}-error`} className={page.fieldError}>
        {errors[key]}
      </p>
    ) : null;

  const title = existing ? "Edit Item" : "New Item";
  const subtitle = existing
    ? "Quotes already written keep the price and details they had."
    : "Something you sell, something you buy, or both.";

  // Everything between the title and the buttons: the same in both frames.
  const content = (
    <>
      {!allowed && (
        <p className={page.notice}>
          You can view items but not {existing ? "edit" : "add"} them.
        </p>
      )}
      {errors.form && (
        <p ref={bannerRef} className={page.banner} role="alert">
          {errors.form}
        </p>
      )}

      {/* ---- The item ---- */}
      <section className={page.card} aria-labelledby="item-card-item">
        <h2 id="item-card-item" className={page.cardTitle}>
          Item
        </h2>
        <div className={page.pair}>
          <div className={`${page.field} ${page.fieldWide}`}>
            <label className={page.label} htmlFor="item-name">
              Name<span className={page.required}>*</span>
            </label>
            <input
              id="item-name"
              className={page.input}
              value={values.name}
              aria-invalid={errors.name ? true : undefined}
              aria-describedby={errors.name ? "item-name-error" : undefined}
              onChange={(event) => set("name", event.target.value)}
            />
            {fieldError("name")}
          </div>
          <div className={page.field}>
            <label className={page.label} htmlFor="item-code">
              Item code (SKU)
            </label>
            <input
              id="item-code"
              className={page.input}
              value={values.item_code}
              placeholder="e.g. ITM-0007"
              aria-invalid={errors.item_code ? true : undefined}
              aria-describedby={
                errors.item_code ? "item-item_code-error" : "item-code-hint"
              }
              onChange={(event) => set("item_code", event.target.value)}
            />
            {fieldError("item_code") ?? (
              <p id="item-code-hint" className={page.hint}>
                Optional. Your own code or the OEM part number; unique when
                given.
              </p>
            )}
          </div>
          <fieldset
            className={page.field}
            style={{ border: "none", margin: 0, padding: 0 }}
          >
            <legend
              className={page.label}
              style={{ padding: 0, marginBottom: "var(--space-2)" }}
            >
              Type
            </legend>
            <div className={styles.segmented}>
              {(["GOODS", "SERVICE"] as ItemType[]).map((type) => (
                <label
                  key={type}
                  className={styles.segment}
                  data-checked={String(values.item_type === type)}
                >
                  <input
                    type="radio"
                    name="item-type"
                    checked={values.item_type === type}
                    disabled={type === "SERVICE" && trackedAlready}
                    title={
                      type === "SERVICE" && trackedAlready
                        ? "Its stock is tracked, so it stays goods."
                        : undefined
                    }
                    onChange={() => {
                      set("item_type", type);
                      // A service (an AMC, a visit) is never stocked.
                      if (type === "SERVICE") set("track_inventory", false);
                    }}
                  />
                  {type === "GOODS" ? "Goods" : "Service"}
                </label>
              ))}
            </div>
          </fieldset>
          <div className={page.field}>
            <label className={page.label} htmlFor="item-unit">
              {/* Required for goods, optional for a service (the owner, 2026-11-27). */}
              Unit{!isService && <span className={page.required}>*</span>}
            </label>
            <select
              id="item-unit"
              className={page.select}
              value={values.unit}
              aria-invalid={errors.unit ? true : undefined}
              aria-describedby={errors.unit ? "item-unit-error" : undefined}
              onChange={(event) => set("unit", event.target.value)}
            >
              {(isService || !values.unit) && (
                <option value="">
                  {isService ? "No unit" : "Pick a unit"}
                </option>
              )}
              {UNITS.map((unit) => (
                <option key={unit} value={unit}>
                  {unit}
                </option>
              ))}
            </select>
            {fieldError("unit")}
          </div>
          <div className={page.field}>
            <label className={page.label} htmlFor="item-hsn">
              {taxCode} code
            </label>
            <input
              id="item-hsn"
              className={page.input}
              value={values.hsn}
              onChange={(event) => set("hsn", event.target.value)}
            />
          </div>
          <div className={`${page.field} ${page.fieldWide}`}>
            <span className={page.label} id="item-image-label">
              Image
            </span>
            <div className={styles.imageRow}>
              {existing?.image && !removeImage && !values.image && (
                <img className={styles.thumb} src={existing.image} alt="" />
              )}
              <label className={styles.fileButton}>
                {values.image
                  ? values.image.name
                  : existing?.image && !removeImage
                    ? "Replace image"
                    : "Choose image"}
                <input
                  type="file"
                  accept="image/png,image/jpeg"
                  hidden
                  aria-labelledby="item-image-label"
                  onChange={(event) =>
                    set("image", event.target.files?.[0] ?? null)
                  }
                />
              </label>
              {(values.image || (existing?.image && !removeImage)) && (
                <button
                  type="button"
                  className={styles.linkButton}
                  onClick={() => {
                    set("image", null);
                    setRemoveImage(true);
                  }}
                >
                  Remove
                </button>
              )}
            </div>
          </div>
        </div>
      </section>

      {errors.sections && (
        <p className={page.banner} role="alert">
          {errors.sections}
        </p>
      )}

      {/* ---- Where it is filed (R3) ---- */}
      {((isOwner && !existing) || atOrganisation) && (
        <section className={page.card} aria-labelledby="item-card-where">
          <h2 id="item-card-where" className={page.cardTitle}>
            Where it is filed
          </h2>
          {isOwner && !existing && (
            <div className={page.field}>
              <label className={page.label} htmlFor="item-territory">
                Territory
              </label>
              <select
                id="item-territory"
                className={page.select}
                value={territory}
                onChange={(event) => setTerritory(event.target.value)}
              >
                <option value="">The organisation</option>
                {places.map((place) => (
                  <option key={place.id} value={place.id}>
                    {`${place.name} (${KIND_LABEL[place.kind]})`}
                  </option>
                ))}
              </select>
              <p className={page.hint}>
                A territory&rsquo;s item is used there only; its own people see and change it.
              </p>
            </div>
          )}
          {atOrganisation && (
            <label className={styles.sectionToggle}>
              <input
                type="checkbox"
                checked={shared}
                onChange={(event) => setShared(event.target.checked)}
              />
              Shared with every territory
            </label>
          )}
          {atOrganisation && (
            <p className={page.hint}>
              Every territory may use it on its records, but only the organisation changes it.
              Switching it off stops new use; records already using it keep it.
            </p>
          )}
        </section>
      )}

      {/* ---- Sales information ---- */}
      <section className={page.card} aria-labelledby="item-card-sales">
        <label className={styles.sectionToggle} id="item-card-sales">
          <input
            type="checkbox"
            checked={values.is_sellable}
            onChange={(event) => set("is_sellable", event.target.checked)}
          />
          Sales information
        </label>
        {/* The fields appear only while the section is ticked (the owner, 2026-11-27). */}
        {values.is_sellable && (
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="item-price">
                Selling price (₹)<span className={page.required}>*</span>
              </label>
              <input
                id="item-price"
                className={page.input}
                inputMode="decimal"
                value={values.base_price}
                aria-invalid={errors.base_price ? true : undefined}
                aria-describedby={
                  errors.base_price
                    ? "item-base_price-error"
                    : "item-price-hint"
                }
                onChange={(event) => set("base_price", event.target.value)}
              />
              {fieldError("base_price") ?? (
                <p id="item-price-hint" className={page.hint}>
                  Per unit, before tax. Quotes copy it.
                </p>
              )}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="item-gst">
                Tax
              </label>
              <select
                id="item-gst"
                className={page.select}
                value={values.gst_rate}
                onChange={(event) => set("gst_rate", event.target.value)}
              >
                {GST_RATES.map((rate) => (
                  <option key={rate} value={rate}>
                    GST {rate}%
                  </option>
                ))}
              </select>
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="item-sales-description">
                Sales description
              </label>
              <textarea
                id="item-sales-description"
                className={page.textarea}
                rows={3}
                value={values.sales_description}
                onChange={(event) =>
                  set("sales_description", event.target.value)
                }
              />
              <p className={page.hint}>
                Printed on quote lines under the item's name.
              </p>
            </div>
          </div>
        )}
      </section>

      {/* ---- Purchase information ---- */}
      <section className={page.card} aria-labelledby="item-card-purchase">
        <label className={styles.sectionToggle} id="item-card-purchase">
          <input
            type="checkbox"
            checked={values.is_purchasable}
            onChange={(event) => set("is_purchasable", event.target.checked)}
          />
          Purchase information
        </label>
        {values.is_purchasable && (
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="item-cost">
                Cost price (₹)<span className={page.required}>*</span>
              </label>
              <input
                id="item-cost"
                className={page.input}
                inputMode="decimal"
                value={values.cost_price}
                aria-invalid={errors.cost_price ? true : undefined}
                aria-describedby={
                  errors.cost_price ? "item-cost_price-error" : undefined
                }
                onChange={(event) => set("cost_price", event.target.value)}
              />
              {fieldError("cost_price")}
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label
                className={page.label}
                htmlFor="item-purchase-description"
              >
                Purchase description
              </label>
              <textarea
                id="item-purchase-description"
                className={page.textarea}
                rows={3}
                value={values.purchase_description}
                onChange={(event) =>
                  set("purchase_description", event.target.value)
                }
              />
            </div>
          </div>
        )}
      </section>

      {/* ---- Inventory (the Inventory app only, 2026-12-22) ---- */}
      {showStock && (
        <section className={page.card} aria-labelledby="item-card-inventory">
          <label className={styles.sectionToggle} id="item-card-inventory">
            <input
              type="checkbox"
              checked={Boolean(values.track_inventory)}
              disabled={isService || trackedAlready}
              onChange={(event) => set("track_inventory", event.target.checked)}
            />
            Track inventory for this item
          </label>
          <p className={page.hint}>
            {isService
              ? "Services and AMCs are not stocked."
              : trackedAlready
                ? "Stock is tracked for this item; it moves by receives, packages and adjustments."
                : "Goods only. Once switched on, tracking stays on."}
          </p>
          {tracking && (
            <div className={page.pair}>
              <div className={page.field}>
                <label className={page.label} htmlFor="item-opening-stock">
                  Opening stock{values.unit ? ` (${values.unit})` : ""}
                </label>
                <input
                  id="item-opening-stock"
                  className={page.input}
                  inputMode="numeric"
                  readOnly={trackedAlready}
                  value={values.opening_stock ?? ""}
                  placeholder="0"
                  aria-invalid={errors.opening_stock ? true : undefined}
                  aria-describedby={
                    errors.opening_stock ? "item-opening_stock-error" : "item-opening-hint"
                  }
                  onChange={(event) => set("opening_stock", event.target.value)}
                />
                {fieldError("opening_stock") ?? (
                  <p id="item-opening-hint" className={page.hint}>
                    {trackedAlready
                      ? "Fixed once saved. Change stock through Stock Adjustments."
                      : "What you hold today, in whole units. Fixed once saved."}
                  </p>
                )}
              </div>
              <div className={page.field}>
                <label className={page.label} htmlFor="item-reorder-point">
                  Reorder level{values.unit ? ` (${values.unit})` : ""}
                </label>
                <input
                  id="item-reorder-point"
                  className={page.input}
                  inputMode="numeric"
                  value={values.reorder_point ?? ""}
                  aria-invalid={errors.reorder_point ? true : undefined}
                  aria-describedby={
                    errors.reorder_point ? "item-reorder_point-error" : "item-reorder-hint"
                  }
                  onChange={(event) => set("reorder_point", event.target.value)}
                />
                {fieldError("reorder_point") ?? (
                  <p id="item-reorder-hint" className={page.hint}>
                    Optional. Marked low on stock at or below it.
                  </p>
                )}
              </div>
              {values.is_purchasable ? (
                <p className={`${page.hint} ${page.fieldWide}`}>
                  Valued at the cost price above
                  {isPrice(values.cost_price) ? ` (${rupees(values.cost_price)} per unit)` : ""}.
                </p>
              ) : (
                <div className={page.field}>
                  <label className={page.label} htmlFor="item-stock-cost">
                    Cost price (₹)<span className={page.required}>*</span>
                  </label>
                  <input
                    id="item-stock-cost"
                    className={page.input}
                    inputMode="decimal"
                    value={values.cost_price}
                    aria-invalid={errors.cost_price ? true : undefined}
                    aria-describedby={
                      errors.cost_price ? "item-cost_price-error" : "item-stock-cost-hint"
                    }
                    onChange={(event) => set("cost_price", event.target.value)}
                  />
                  {fieldError("cost_price") ?? (
                    <p id="item-stock-cost-hint" className={page.hint}>
                      Per unit. Stock is valued at it.
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
        </section>
      )}
    </>
  );

  const buttons = (
    <>
      <button type="submit" form={formId} className={page.btnPrimary} disabled={saving || !allowed}>
        {saving ? "Saving…" : "Save Item"}
      </button>
      <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
        Cancel
      </button>
    </>
  );

  if (variant === "dialog") {
    return (
      <>
        <div className={dialog.header}>
          <div>
            <h2 className={dialog.title}>{title}</h2>
            <p className={dialog.description}>{subtitle}</p>
          </div>
          <button type="button" className={dialog.closeBtn} onClick={onCancel} aria-label="Close">
            <CloseIcon />
          </button>
        </div>
        <form id={formId} className={dialog.form} onSubmit={handleSubmit} noValidate>
          <div className={`${dialog.body} ${styles.dialogBody}`}>{content}</div>
          <div className={dialog.footer}>{buttons}</div>
        </form>
      </>
    );
  }

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onCancel} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{title}</h1>
            <p className={page.subtitle}>{subtitle}</p>
          </div>
        </div>
      </header>

      <form id={formId} className={page.body} onSubmit={handleSubmit} noValidate>
        {content}
      </form>

      <footer className={page.footer}>{buttons}</footer>
    </div>
  );
}

function CloseIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <line x1="18" y1="6" x2="6" y2="18" />
      <line x1="6" y1="6" x2="18" y2="18" />
    </svg>
  );
}
