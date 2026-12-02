import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { Customer } from "../api/types";
import { CustomerPicker } from "./CustomerPicker";
import { CUSTOMER_EXTRAS, contactPerson } from "../../../../shell/__tests__/factories";

const c = (id: string, name: string): Customer => ({
  id,
  name,
  email: "ravi@example.com",
  ...CUSTOMER_EXTRAS,
  billing_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
  shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
  contacts: [contactPerson(`ct-${id}`, "Ravi", "", "9")],
  created_at: "",
});
const CUSTOMERS = [c("1", "ABC Industries"), c("2", "Kandhan Traders")];

function Harness({
  customers = CUSTOMERS,
  onAddNew = () => undefined,
}: {
  customers?: Customer[];
  onAddNew?: (name: string) => void;
}) {
  const [name, setName] = useState("");
  const [id, setId] = useState<string | null>(null);
  const type = (v: string) => {
    const m = customers.find((x) => x.name.toLowerCase() === v.trim().toLowerCase());
    setName(m ? m.name : v);
    setId(m ? m.id : null);
  };
  return <CustomerPicker customers={customers} value={name} selectedId={id} onType={type} onPick={(x) => type(x.name)} onAddNew={onAddNew} />;
}

describe("CustomerPicker", () => {
  it("lists existing customers as soon as the field is focused", () => {
    render(<Harness />);
    fireEvent.focus(screen.getByRole("combobox"));
    expect(screen.getByText("ABC Industries")).toBeInTheDocument();
    expect(screen.getByText("Kandhan Traders")).toBeInTheDocument();
  });

  it("picking one marks it picked", () => {
    render(<Harness />);
    fireEvent.focus(screen.getByRole("combobox"));
    fireEvent.mouseDown(screen.getByText("Kandhan Traders"));
    expect(screen.getByRole("combobox")).toHaveValue("Kandhan Traders");
    expect(screen.getByText("✓ Customer picked")).toBeInTheDocument();
  });

  it("a typed unknown name is not a customer: it offers New Customer with that name", () => {
    // 2026-11-27: the enquiry never makes a customer by itself any more.
    const onAddNew = vi.fn();
    render(<Harness onAddNew={onAddNew} />);
    const input = screen.getByRole("combobox");
    fireEvent.focus(input);
    fireEvent.change(input, { target: { value: "Sri Water" } });
    expect(screen.getByText(/Pick a customer from the list, or add a new one/)).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByText(/Add new customer “Sri Water”/));
    expect(onAddNew).toHaveBeenCalledWith("Sri Water");
  });

  it("typing an existing name in another case matches it", () => {
    render(<Harness />);
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "abc industries" } });
    expect(screen.getByText("✓ Customer picked")).toBeInTheDocument();
  });

  it("with no customers yet it says so instead of showing nothing", () => {
    render(<Harness customers={[]} />);
    fireEvent.focus(screen.getByRole("combobox"));
    expect(screen.getByText(/No customers yet/)).toBeInTheDocument();
  });
});
