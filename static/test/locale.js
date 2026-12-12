const storageKey = "idverify-language";
const english = {
  pageTitle: "Face Verification | IDVerify",
  heroHeading: "Face",
  heroAccent: "verification",
  heroIntro: "Take or upload a photo of your ID card and a selfie, then compare the faces in both photos.",
  photoHeading: "Verification photos",
  or: "or",
  upTo: "up to",
  perPhoto: "per photo",
  photoDisclosure: "Each photo is sent to the verification service for checking as soon as you select or capture it.",
  retentionDisclosure: "Face crops may be saved for review.",
  idTitle: "ID card photo",
  idGuide: "Photograph the front of your ID card with all four edges visible.",
  idPreview: "ID card photo preview",
  idCameraTitle: "Photograph your ID card",
  idCameraLabel: "Camera for ID card photo",
  idUploadLabel: "Upload photo of your ID card",
  selfieTitle: "Selfie",
  selfieGuide: "Face the camera directly in good lighting.",
  selfiePreview: "Selfie preview",
  selfieCameraTitle: "Take a selfie",
  selfieCameraLabel: "Camera for selfie",
  selfieUploadLabel: "Upload photo for selfie",
  camera: "Camera",
  upload: "Upload photo",
  compare: "Compare photos",
  similarity: "Similarity score",
  resultDetails: "Result details",
  auditReference: "Review record ID",
  captureDiagnostics: "Photo check references",
  idReference: "ID card",
  selfieReference: "Selfie",
  closeCamera: "Close camera",
  takePhoto: "Take photo",
  switchCamera: "Switch front / back camera",
  cancel: "Cancel",
};

// If configuration is unreachable, keep uploads within both environments' limits.
const defaultConfig = Object.freeze({ max_image_bytes: 2 * 1024 * 1024, audit_enabled: true });

async function loadConfig() {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 3_000);
  try {
    const response = await fetch("/test-config", { signal: controller.signal });
    if (!response.ok) return defaultConfig;
    const config = await response.json();
    if (!Number.isSafeInteger(config.max_image_bytes) || config.max_image_bytes <= 0
      || typeof config.hosted !== "boolean" || typeof config.audit_enabled !== "boolean") {
      return defaultConfig;
    }
    return Object.freeze(config);
  } catch {
    return defaultConfig;
  } finally {
    clearTimeout(timeout);
  }
}

export const uiConfig = typeof document === "undefined" ? Promise.resolve(defaultConfig) : loadConfig();

const translated = [];
let language = "ar";
let toggle;

function renderConfig(config) {
  const limitMiB = config.max_image_bytes / (1024 * 1024);
  document.querySelector("#photo-limit-value").textContent = `${limitMiB} MiB`;
  document.querySelector("#photo-limit").hidden = false;
  document.querySelector("#retention-disclosure").hidden = !config.audit_enabled;
}

export function getLanguage() {
  return language;
}

function renderLanguage() {
  const root = document.documentElement;
  root.lang = language;
  root.dir = language === "en" ? "ltr" : "rtl";
  for (const { node, attribute, value } of translated) {
    if (attribute) node.setAttribute(attribute, value[language]);
    else node.textContent = value[language];
  }

  toggle.lang = language === "en" ? "ar" : "en";
  toggle.dir = language === "en" ? "rtl" : "ltr";
  toggle.textContent = language === "en" ? "العربية" : "English";
}

export function setLanguage(nextLanguage) {
  if ((nextLanguage !== "ar" && nextLanguage !== "en") || nextLanguage === language) return;
  language = nextLanguage;
  renderLanguage();
  try {
    localStorage.setItem(storageKey, language);
  } catch {
    // The interface can still switch languages when storage is unavailable.
  }
  window.dispatchEvent(new Event("idverify-languagechange"));
}

if (typeof document !== "undefined") {
  for (const [marker, attribute] of [
    ["data-i18n", null], ["data-i18n-label", "aria-label"],
    ["data-i18n-alt", "alt"], ["data-i18n-heading", "data-heading"],
  ]) {
    for (const node of document.querySelectorAll(`[${marker}]`)) {
      translated.push({
        node,
        attribute,
        value: {
          ar: attribute ? node.getAttribute(attribute) : node.textContent,
          en: english[node.getAttribute(marker)],
        },
      });
    }
  }

  try {
    if (localStorage.getItem(storageKey) === "en") language = "en";
  } catch {
    // Keep the default language when storage is unavailable.
  }
  toggle = document.querySelector("#language-toggle");
  renderLanguage();
  toggle.addEventListener("click", () => setLanguage(language === "ar" ? "en" : "ar"));
  toggle.hidden = false;
  void uiConfig.then(renderConfig);
}
