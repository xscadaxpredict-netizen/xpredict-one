import { Link } from "react-router-dom";
import {
  TrendingUp,
  Wrench,
  Headphones,
  ShoppingCart,
  Calculator,
  ArrowRight,
  Layers,
  Compass,
} from "lucide-react";
import { useShellContext } from "../../../shell/context";
import { useAccess } from "../../../shell/access";
import styles from "./GettingStarted.module.css";

interface ModuleCardConfig {
  id: string;
  /** Module key the role must hold --- the same keys navigation.ts uses. */
  module?: string;
  /** Or, for a module on DMS's section tree (Services), the section it must see. */
  section?: string;
  title: string;
  description: string;
  icon: typeof TrendingUp;
  iconBg: string;
  primaryPath: string;
  primaryActionLabel: string;
  screens: Array<{ label: string; path: string }>;
}

export function GettingStarted() {
  const { membership } = useShellContext();
  const access = useAccess();
  const basePath = `/${membership.org_slug}/dms`;

  const allModules: ModuleCardConfig[] = [
    {
      id: "sales",
      module: "sales",
      title: "Sales Management",
      description:
        "Commercial workflow from initial lead capture and RFQs to quotation generation, margin calculations, and confirmed sales orders.",
      icon: TrendingUp,
      iconBg: "linear-gradient(135deg, #2563eb, #1d4ed8)",
      primaryPath: `${basePath}/dashboard?view=sales`,
      primaryActionLabel: "Open Sales Dashboard",
      screens: [
        { label: "Sales Dashboard", path: `${basePath}/dashboard?view=sales` },
        { label: "Enquiries & Leads", path: `${basePath}/sales/enquiries` },
        { label: "Sales Orders", path: `${basePath}/sales/orders` },
        { label: "Quotations", path: `${basePath}/sales/quotations` },
      ],
    },
    {
      // SERVICES replaced the old Site Services (the owner, 2026-12-11).
      id: "services",
      section: "services",
      title: "Services",
      description:
        "After-sales work on installed assets: service requests, work orders, technician appointments, signed service reports, AMC plans and scheduled maintenance.",
      icon: Wrench,
      iconBg: "linear-gradient(135deg, #059669, #047857)",
      primaryPath: `${basePath}/services/work-orders`,
      primaryActionLabel: "Open Work Orders",
      screens: [
        { label: "Assets", path: `${basePath}/services/assets` },
        { label: "Requests", path: `${basePath}/services/requests` },
        { label: "Work Orders", path: `${basePath}/services/work-orders` },
        { label: "Service Reports", path: `${basePath}/services/service-reports` },
        { label: "AMC Plans", path: `${basePath}/services/amc-plans` },
      ],
    },
    {
      id: "tech-support",
      module: "tech-support",
      title: "Installation & Tech Support",
      description:
        "Field enablement resources: interactive equipment manuals, instructional video library, on-demand callback requests, and support tickets.",
      icon: Headphones,
      iconBg: "linear-gradient(135deg, #7c3aed, #6d28d9)",
      primaryPath: `${basePath}/tech-support/manuals`,
      primaryActionLabel: "View Support & Manuals",
      screens: [
        { label: "User Manuals", path: `${basePath}/tech-support/manuals` },
        { label: "Machine Videos", path: `${basePath}/tech-support/videos` },
        { label: "Request for Call", path: `${basePath}/tech-support/calls` },
        { label: "Raise Ticket", path: `${basePath}/tech-support/tickets` },
      ],
    },
    {
      id: "ecommerce",
      module: "ecommerce",
      title: "E-Commerce & Spare Parts",
      description:
        "Direct procurement store for OEM spare parts, consumable supplies, accessories, and automated order fulfillment tracking.",
      icon: ShoppingCart,
      iconBg: "linear-gradient(135deg, #d97706, #b45309)",
      primaryPath: `${basePath}/ecommerce/catalog`,
      primaryActionLabel: "Go to Parts Store",
      screens: [
        { label: "Store Dashboard", path: `${basePath}/dashboard?view=ecommerce` },
        { label: "Store Catalog", path: `${basePath}/ecommerce/catalog` },
        { label: "My Orders", path: `${basePath}/ecommerce/orders` },
      ],
    },
    {
      id: "tools",
      module: "tools",
      title: "Engineering Tools & Calculators",
      description:
        "Technical sizing utilities: plant capacity calculators, site feasibility evaluation forms, and marketing collateral repository.",
      icon: Calculator,
      iconBg: "linear-gradient(135deg, #0891b2, #0e7490)",
      primaryPath: `${basePath}/tools/calculator`,
      primaryActionLabel: "Open Calculators",
      screens: [
        { label: "Capacity Calculator", path: `${basePath}/tools/calculator` },
        { label: "Site Feasibility", path: `${basePath}/tools/feasibility` },
        { label: "Marketing Kit", path: `${basePath}/tools/marketing` },
      ],
    },
    // No "Master Configuration" card: Load Master Data moved behind the gear
    // as DMS settings -> Masters (the owner, 2026-11-25).
  ];

  // Only the modules this role can open, same rule as the sidebar.
  const modules = allModules.filter((m) =>
    m.section ? access.canSee(m.section) : m.module ? access.hasModule(m.module) : false,
  );

  const lifecycleStages = [
    {
      number: "Stage 01",
      name: "Enquiries & Sales",
      detail: "Lead intake, quote generation, and sales pipeline tracking.",
    },
    {
      number: "Stage 02",
      name: "Feasibility & Sizing",
      detail: "Capacity calculations and site compatibility assessments.",
    },
    {
      number: "Stage 03",
      name: "Orders & Production",
      detail: "Confirmed purchase orders, timer specifications & machine parameters.",
    },
    {
      number: "Stage 04",
      name: "Installation & Setup",
      detail: "Instructional videos, user manuals, and commissioning handover.",
    },
    {
      number: "Stage 05",
      name: "Service & Maintenance",
      detail: "Recurring AMC visits, water test logs, and field reports.",
    },
    {
      number: "Stage 06",
      name: "Parts & Support",
      detail: "Genuine spares ordering, call requests, and ticket resolution.",
    },
  ];

  return (
    <div className={styles.container}>
      <section className={styles.welcome}>
        <h2 className={styles.welcomeTitle}>Welcome to Dealer Management System (DMS)</h2>
        <p className={styles.welcomeText}>
          Your unified operations platform for {membership.org_name}, handling everything from
          sales and production to ongoing maintenance, engineering calculations, and spare parts
          procurement.
        </p>
      </section>

      {/* End-to-End Lifecycle Journey */}
      <section className={styles.lifecycleSection}>
        <div className={styles.sectionHeader}>
          <h2 className={styles.sectionTitle}>
            <Layers size={20} color="var(--color-primary)" />
            End-to-End Dealership Ecosystem
          </h2>
          <p className={styles.sectionDescription}>
            How Xpredict DMS powers your organization across the complete machinery and client lifecycle:
          </p>
        </div>

        <div className={styles.flowGrid}>
          {lifecycleStages.map((stage) => (
            <div key={stage.number} className={styles.flowStep}>
              <span className={stage.number.includes("01") ? styles.stepNumber : styles.stepNumber}>
                {stage.number}
              </span>
              <h3 className={stage.name ? styles.stepName : styles.stepName}>{stage.name}</h3>
              <p className={styles.stepDetail}>{stage.detail}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Modules Grid */}
      <section>
        <div className={styles.sectionHeader}>
          <h2 className={styles.sectionTitle}>
            <Compass size={20} color="var(--color-primary)" />
            Available Modules & Workflows
          </h2>
          <p className={styles.sectionDescription}>
            Select any module to start managing your daily operations:
          </p>
        </div>

        <div className={styles.modulesGrid}>
          {modules.map((mod) => {
            const Icon = mod.icon;
            return (
              <div key={mod.id} className={styles.moduleCard}>
                <div className={styles.cardTop}>
                  <div className={styles.cardHeaderRow}>
                    <div className={styles.iconBox} style={{ background: mod.iconBg }}>
                      <Icon size={22} />
                    </div>
                    <span className={styles.statusPill}>
                      <span className={styles.statusDot} />
                      Active & Ready
                    </span>
                  </div>

                  <div>
                    <h3 className={styles.cardTitle}>{mod.title}</h3>
                    <p className={styles.cardDesc}>{mod.description}</p>
                  </div>

                  <div>
                    <div className={styles.quickLinksTitle}>Quick Access Screens</div>
                    <ul className={styles.linksList}>
                      {mod.screens.map((screen) => (
                        <li key={screen.path}>
                          <Link to={screen.path} className={styles.screenLink}>
                            <span>{screen.label}</span>
                            <ArrowRight size={10} />
                          </Link>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                <div className={styles.cardFooter}>
                  <Link to={mod.primaryPath} className={styles.openModuleBtn}>
                    <span>{mod.primaryActionLabel}</span>
                    <ArrowRight size={15} />
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
