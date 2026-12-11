import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { ModulePlaceholderScreen } from "../../shell/screens/ModulePlaceholderScreen";
import { BankAccountsScreen } from "./screens/BankAccountsScreen";
import { CommissionsScreen } from "./screens/CommissionsScreen";
import { InvoiceFormScreen } from "./screens/InvoiceFormScreen";
import { InvoicesScreen } from "./screens/InvoicesScreen";
import { PaymentFormScreen } from "./screens/PaymentFormScreen";
import { PaymentsScreen } from "./screens/PaymentsScreen";
import { SalesOrderFormScreen } from "./screens/SalesOrderFormScreen";
import { SalesOrdersScreen } from "./screens/SalesOrdersScreen";

const routes: ModuleRoute[] = [
  {
    path: "dashboard",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Accounts Overview"
        description="Receivables, payables, cash flow, and GST summary will appear here."
      />
    ),
  },
  // Sales: Sales Orders, Invoices, Payments Received (mirrored from DMS)
  { path: "sales/orders", module: null, element: <SalesOrdersScreen /> },
  { path: "sales/orders/new", module: null, element: <SalesOrderFormScreen /> },
  { path: "sales/orders/:orderId", module: null, element: <SalesOrdersScreen /> },
  { path: "sales/orders/:orderId/edit", module: null, element: <SalesOrderFormScreen /> },

  { path: "sales/invoices", module: null, element: <InvoicesScreen /> },
  { path: "sales/invoices/new", module: null, element: <InvoiceFormScreen /> },
  { path: "sales/invoices/:invoiceId", module: null, element: <InvoicesScreen /> },

  { path: "sales/payments", module: null, element: <PaymentsScreen /> },
  { path: "sales/payments/new", module: null, element: <PaymentFormScreen /> },
  { path: "sales/payments/:paymentId", module: null, element: <PaymentsScreen /> },

  {
    path: "sales/returns",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Sales Returns"
        description="Returned sales orders and billing return adjustments will appear here."
        actionLabel="New Sales Return"
      />
    ),
  },
  {
    path: "sales/credit-notes",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Credit Notes"
        description="Sales returns and invoice credit adjustments will appear here."
        actionLabel="New Credit Note"
      />
    ),
  },

  // Payables (placeholder until backend built)
  {
    path: "payables/bills",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Bills"
        description="Supplier bills matched against purchase orders and GRNs will appear here."
        actionLabel="New Bill"
      />
    ),
  },
  {
    path: "payables/payments",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Payments Made"
        description="Outgoing vendor payments and bank transfers will appear here."
        actionLabel="Record Payment"
      />
    ),
  },
  {
    path: "payables/expenses",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Expenses"
        description="Field travel, installation, and operational expenses will appear here."
        actionLabel="New Expense"
      />
    ),
  },

  // Dealer Payouts: Commissions (mirrored from DMS)
  { path: "payouts/commissions", module: null, element: <CommissionsScreen /> },

  // Banking & Accounting: Bank Accounts (mirrored from DMS)
  { path: "banking/accounts", module: null, element: <BankAccountsScreen /> },
  {
    path: "accounting/chart-of-accounts",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Chart of Accounts"
        description="Asset, liability, income, and expense ledger accounts will appear here."
        actionLabel="New Account"
      />
    ),
  },
  {
    path: "accounting/tax-reports",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="GST & Tax Reports"
        description="GSTR summaries, HSN totals, and tax filings will appear here."
      />
    ),
  },
];

export default function AccountsRoutes() {
  return <ModuleRoutes routes={routes} />;
}
