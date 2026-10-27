import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { fetchHealth, type HealthResponse } from "../services/api";

type State =
  | { kind: "checking" }
  | { kind: "connected"; health: HealthResponse }
  | { kind: "unreachable" };

export default function BackendStatus() {
  const { t, i18n } = useTranslation();
  const [state, setState] = useState<State>({ kind: "checking" });

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((health) => setState({ kind: "connected", health }))
      .catch(() => {
        if (!controller.signal.aborted) setState({ kind: "unreachable" });
      });
    return () => controller.abort();
  }, []);

  const dot =
    state.kind === "connected"
      ? "bg-emerald-500"
      : state.kind === "unreachable"
        ? "bg-rose-500"
        : "bg-amber-400";

  return (
    <section aria-labelledby="status-title" className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      <h2 id="status-title" className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
        {t("status.title")}
      </h2>
      <p role="status" className="mt-3 flex items-center gap-2 text-base font-medium">
        <span aria-hidden="true" className={`inline-block h-2.5 w-2.5 rounded-full ${dot}`} />
        {state.kind === "checking" && t("status.checking")}
        {state.kind === "connected" && t("status.connected")}
        {state.kind === "unreachable" && t("status.unreachable")}
      </p>
      {state.kind === "connected" && (
        <ul className="mt-2 space-y-0.5 text-sm text-slate-600 dark:text-slate-400">
          <li>{t("status.version", { version: state.health.version })}</li>
          <li>{t("status.environment", { environment: state.health.environment })}</li>
          <li>
            {t("status.checkedAt", {
              time: new Date(state.health.timestamp).toLocaleString(i18n.language === "hi" ? "hi-IN" : "en-IN"),
            })}
          </li>
        </ul>
      )}
    </section>
  );
}
