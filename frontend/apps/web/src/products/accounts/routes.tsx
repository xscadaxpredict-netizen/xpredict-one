import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import ProductSettingsRoutes from "../dms/app-settings/ProductSettingsRoutes";
import { AccountsDashboardScreen } from "./screens/AccountsDashboardScreen";
import { BankAccountsScreen } from "./screens/BankAccountsScreen";
import { BillFormScreen } from "./screens/BillFormScreen";
import { BillsScreen } from "./screens/BillsScreen";
import { CommissionsScreen } from "./screens/CommissionsScreen";
import { CreditNoteFormScreen } from "./screens/CreditNoteFormScreen";
import { CreditNotesScreen } from "./screens/CreditNotesScreen";
import { CustomerFormScreen } from "./screens/CustomerFormScreen";
import { CustomerStatementScreen } from "./screens/CustomerStatementScreen";
import { CustomersScreen } from "./screens/CustomersScreen";
import { ExpenseFormScreen } from "./screens/ExpenseFormScreen";
import { ExpensesScreen } from "./screens/ExpensesScreen";
import { InvoiceFormScreen } from "./screens/InvoiceFormScreen";
import { InvoicesScreen } from "./screens/InvoicesScreen";
import { ItemFormScreen } from "./screens/ItemFormScreen";
import { ItemsScreen } from "./screens/ItemsScreen";
import { PaymentFormScreen } from "./screens/PaymentFormScreen";
import { PaymentMadeFormScreen } from "./screens/PaymentMadeFormScreen";
import { PaymentsMadeScreen } from "./screens/PaymentsMadeScreen";
import { PaymentsScreen } from "./screens/PaymentsScreen";
import { PurchaseOrderFormScreen } from "./screens/PurchaseOrderFormScreen";
import { PurchaseOrdersScreen } from "./screens/PurchaseOrdersScreen";
import { SalesOrderFormScreen } from "./screens/SalesOrderFormScreen";
import { SalesOrdersScreen } from "./screens/SalesOrdersScreen";
import { SalesReturnFormScreen } from "./screens/SalesReturnFormScreen";
import { SalesReturnsScreen } from "./screens/SalesReturnsScreen";
import { VendorFormScreen } from "./screens/VendorFormScreen";
import { VendorsScreen } from "./screens/VendorsScreen";

const routes: ModuleRoute[] = [
  // Accounts Home: company-wise receivables / payables, and a company's statement (2026-12-16)
  { path: "dashboard", module: null, element: <AccountsDashboardScreen /> },
  { path: "dashboard/statement/:customerKey", module: null, element: <CustomerStatementScreen /> },
  // Sales: Customers, Items, Sales Orders, Invoices, Payments Received (mirrored from DMS)
  { path: "sales/customers", module: null, element: <CustomersScreen /> },
  { path: "sales/customers/new", module: null, element: <CustomerFormScreen /> },
  { path: "sales/customers/:customerId", module: null, element: <CustomersScreen /> },
  { path: "sales/customers/:customerId/edit", module: null, element: <CustomerFormScreen /> },

  { path: "sales/items", module: null, element: <ItemsScreen /> },
  { path: "sales/items/new", module: null, element: <ItemFormScreen /> },
  { path: "sales/items/:itemId", module: null, element: <ItemsScreen /> },
  { path: "sales/items/:itemId/edit", module: null, element: <ItemFormScreen /> },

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

  // Sales Returns & Credit Notes
  { path: "sales/returns", module: null, element: <SalesReturnsScreen /> },
  { path: "sales/returns/new", module: null, element: <SalesReturnFormScreen /> },
  { path: "sales/returns/:returnId", module: null, element: <SalesReturnsScreen /> },
  { path: "sales/returns/:returnId/edit", module: null, element: <SalesReturnFormScreen /> },

  { path: "sales/credit-notes", module: null, element: <CreditNotesScreen /> },
  { path: "sales/credit-notes/new", module: null, element: <CreditNoteFormScreen /> },
  { path: "sales/credit-notes/:creditNoteId", module: null, element: <CreditNotesScreen /> },

  // Payables: Vendors (mirrored from DMS) + Bills/Payments/Expenses
  { path: "payables/vendors", module: null, element: <VendorsScreen /> },
  { path: "payables/vendors/new", module: null, element: <VendorFormScreen /> },
  { path: "payables/vendors/:vendorId", module: null, element: <VendorsScreen /> },
  { path: "payables/vendors/:vendorId/edit", module: null, element: <VendorFormScreen /> },

  // Purchase Orders (DMS's, plus Create bill) and Bills (Accounts models), 2026-12-15
  { path: "payables/purchase-orders", module: null, element: <PurchaseOrdersScreen /> },
  { path: "payables/purchase-orders/new", module: null, element: <PurchaseOrderFormScreen /> },
  { path: "payables/purchase-orders/:poId", module: null, element: <PurchaseOrdersScreen /> },
  { path: "payables/purchase-orders/:poId/edit", module: null, element: <PurchaseOrderFormScreen /> },

  { path: "payables/bills", module: null, element: <BillsScreen /> },
  { path: "payables/bills/new", module: null, element: <BillFormScreen /> },
  { path: "payables/bills/:billId", module: null, element: <BillsScreen /> },

  // Payments Made (against bills) and Expenses (no bill), 2026-12-15
  { path: "payables/payments", module: null, element: <PaymentsMadeScreen /> },
  { path: "payables/payments/new", module: null, element: <PaymentMadeFormScreen /> },
  { path: "payables/payments/:paymentId", module: null, element: <PaymentsMadeScreen /> },

  { path: "payables/expenses", module: null, element: <ExpensesScreen /> },
  { path: "payables/expenses/new", module: null, element: <ExpenseFormScreen /> },
  { path: "payables/expenses/:expenseId", module: null, element: <ExpensesScreen /> },

  // Dealer Payouts: Commissions (mirrored from DMS)
  { path: "payouts/commissions", module: null, element: <CommissionsScreen /> },

  // Banking: Bank Accounts (mirrored from DMS)
  { path: "banking/accounts", module: null, element: <BankAccountsScreen /> },
  // Chart of Accounts / GST & Tax Reports: hidden until built (the owner, 2026-12-16).
  { path: "settings/*", module: null, element: <ProductSettingsRoutes /> },
];

export default function AccountsRoutes() {
  return <ModuleRoutes routes={routes} />;
}
