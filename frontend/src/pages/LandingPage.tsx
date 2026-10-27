import { useTranslation } from "react-i18next";

import BackendStatus from "../components/BackendStatus";
import LanguageToggle from "../components/LanguageToggle";

const MODULES = ["market", "news", "ipo", "performance"] as const;

export default function LandingPage() {
  const { t } = useTranslation();

  return (
    <div className="mx-auto flex min-h-screen max-w-3xl flex-col gap-8 px-4 py-8 sm:px-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">{t("app.name")}</h1>
          <p className="mt-1 text-slate-600 dark:text-slate-400">{t("app.tagline")}</p>
        </div>
        <LanguageToggle />
      </header>

      <main className="flex flex-col gap-8">
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-700/60 dark:bg-amber-950/40 dark:text-amber-200">
          {t("app.phase")}
        </p>

        <BackendStatus />

        <section aria-labelledby="modules-title">
          <h2 id="modules-title" className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {t("modules.title")}
          </h2>
          <ul className="mt-3 grid gap-3 sm:grid-cols-2">
            {MODULES.map((module) => (
              <li key={module} className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <h3 className="font-semibold">{t(`modules.${module}.name`)}</h3>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t(`modules.${module}.description`)}</p>
                <p className="mt-3 inline-block rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                  {t("modules.unavailable")}
                </p>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="mt-auto border-t border-slate-200 pt-4 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
        {t("disclaimer")}
      </footer>
    </div>
  );
}
