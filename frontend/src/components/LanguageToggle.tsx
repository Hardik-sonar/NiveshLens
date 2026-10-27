import { useTranslation } from "react-i18next";

import { SUPPORTED_LANGUAGES, persistLanguage, type Language } from "../i18n";

export default function LanguageToggle() {
  const { t, i18n } = useTranslation();

  function select(language: Language) {
    void i18n.changeLanguage(language);
    persistLanguage(language);
    document.documentElement.lang = language;
  }

  return (
    <div role="group" aria-label={t("language.label")} className="inline-flex rounded-lg border border-slate-300 p-0.5 dark:border-slate-700">
      {SUPPORTED_LANGUAGES.map((language) => {
        const active = i18n.resolvedLanguage === language;
        return (
          <button
            key={language}
            type="button"
            aria-pressed={active}
            onClick={() => select(language)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
              active
                ? "bg-teal-700 text-white"
                : "text-slate-700 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            {t(`language.${language}`)}
          </button>
        );
      })}
    </div>
  );
}
