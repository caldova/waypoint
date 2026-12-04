import enActivity from "./locales/en/activity.json";
import enAgent from "./locales/en/agent.json";
import enAuth from "./locales/en/auth.json";
import enCommon from "./locales/en/common.json";
import enHome from "./locales/en/home.json";
import enInvoices from "./locales/en/invoices.json";
import enQualityStory from "./locales/en/qualityStory.json";
import esActivity from "./locales/es/activity.json";
import esAgent from "./locales/es/agent.json";
import esAuth from "./locales/es/auth.json";
import esCommon from "./locales/es/common.json";
import esHome from "./locales/es/home.json";
import esInvoices from "./locales/es/invoices.json";
import esQualityStory from "./locales/es/qualityStory.json";
import zhTWActivity from "./locales/zh-TW/activity.json";
import zhTWAgent from "./locales/zh-TW/agent.json";
import zhTWAuth from "./locales/zh-TW/auth.json";
import zhTWCommon from "./locales/zh-TW/common.json";
import zhTWHome from "./locales/zh-TW/home.json";
import zhTWInvoices from "./locales/zh-TW/invoices.json";
import zhTWQualityStory from "./locales/zh-TW/qualityStory.json";

/**
 * Resources are bundled statically: the string set is small, and having every
 * locale available synchronously keeps SSR output and hydration identical.
 */
export const resources = {
  en: {
    common: enCommon,
    home: enHome,
    auth: enAuth,
    activity: enActivity,
    qualityStory: enQualityStory,
    agent: enAgent,
    invoices: enInvoices,
  },
  es: {
    common: esCommon,
    home: esHome,
    auth: esAuth,
    activity: esActivity,
    qualityStory: esQualityStory,
    agent: esAgent,
    invoices: esInvoices,
  },
  "zh-TW": {
    common: zhTWCommon,
    home: zhTWHome,
    auth: zhTWAuth,
    activity: zhTWActivity,
    qualityStory: zhTWQualityStory,
    agent: zhTWAgent,
    invoices: zhTWInvoices,
  },
} as const;
