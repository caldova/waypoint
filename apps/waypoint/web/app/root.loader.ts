/**
 * Root loader - provides configuration to the client.
 *
 * This loader runs on the server and exposes:
 * - OpenTelemetry configuration for browser tracing
 * - Environment flags
 *
 * It also keeps the URL in step with the language: visitors who prefer another
 * language (cookie choice, then Accept-Language) are sent from `/x` to e.g. `/es/x`.
 */

import { redirect, type LoaderFunctionArgs } from "react-router";
import { localeRedirect } from "./i18n/locale";

export function loader({ request }: LoaderFunctionArgs) {
  const localizedUrl = localeRedirect(request);
  if (localizedUrl) {
    throw redirect(localizedUrl, { headers: { Vary: "Accept-Language, Cookie" } });
  }

  // Browsers send spans to a same-origin proxy when the web container has an
  // OTLP endpoint. Server-side proxying keeps exporter headers out of the page.
  const hasOtlpEndpoint = Boolean(
    process.env.OTEL_EXPORTER_OTLP_HTTP_ENDPOINT ||
      process.env.ASPIRE_DASHBOARD_OTLP_HTTP_ENDPOINT_URL ||
      process.env.OTEL_EXPORTER_OTLP_ENDPOINT,
  );
  const isDev = process.env.NODE_ENV === "development";

  const otelConfig = {
    serviceName: process.env.OTEL_SERVICE_NAME || "waypoint-web",
    resourceAttributes: process.env.OTEL_RESOURCE_ATTRIBUTES || undefined,
    tracesSampler: process.env.OTEL_TRACES_SAMPLER || undefined,
    otlpHttpEndpoint: hasOtlpEndpoint ? "/otlp/v1/traces" : undefined,
    otlpHeaders: undefined,
  };

  return {
    otelConfig,
    msalConfig: {
      enabled: parseBoolean(process.env.WAYPOINT_MSAL_ENABLED),
      tenantId: process.env.WAYPOINT_MSAL_TENANT_ID || undefined,
      clientId: process.env.WAYPOINT_MSAL_CLIENT_ID || undefined,
      apiScope: process.env.WAYPOINT_MSAL_API_SCOPE || undefined,
      redirectUri: process.env.WAYPOINT_MSAL_REDIRECT_URI || undefined,
    },
    env: {
      DEV: isDev,
      localMode: isDev,
      // Loopback local mode can name its signed-in user (e.g. the offline demo's analyst).
      localUser:
        isDev && process.env.WAYPOINT_LOCAL_USER_EMAIL
          ? {
              email: process.env.WAYPOINT_LOCAL_USER_EMAIL,
              name:
                process.env.WAYPOINT_LOCAL_USER_NAME ||
                process.env.WAYPOINT_LOCAL_USER_EMAIL,
            }
          : null,
      // Offline local bundle: pinned business dates (/api/clock) and bundled source documents.
      localBundle: isDev && parseBoolean(process.env.WAYPOINT_LOCAL_BUNDLE),
      displayTimeZone:
        isDev && parseBoolean(process.env.WAYPOINT_LOCAL_BUNDLE)
          ? process.env.WAYPOINT_DISPLAY_TIME_ZONE || "America/Toronto"
          : undefined,
    },
    buildVersion: typeof __BUILD_VERSION__ !== "undefined" ? __BUILD_VERSION__ : "unknown",
  };
}

function parseBoolean(value: string | undefined) {
  return ["1", "true", "yes", "on"].includes(value?.trim().toLowerCase() ?? "");
}
