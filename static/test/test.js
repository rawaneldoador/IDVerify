import { cameraCapture } from "./camera.js";
import { getLanguage, uiConfig } from "./locale.js";

const form = document.querySelector("#verification-form");
const status = document.querySelector("#status");
const result = document.querySelector("#result");
const readiness = document.querySelector("#readiness");
const diagnostics = document.querySelector("#capture-diagnostics");
const button = form.querySelector('button[type="submit"]');
const inputs = [...form.querySelectorAll('input[type="file"]')];
const cameraButtons = [...form.querySelectorAll("[data-camera]")];
const photos = new Map();
const acceptedTypes = ["image/jpeg", "image/png"];
const bytesPerMiB = 1024 * 1024;
const captureTimeoutMs = 30_000;
const comparisonTimeoutMs = 60_000;
let comparing = false;
let formStatus;
let currentResult;
const decisions = {
  ar: {
    match: ["تطابق الوجهان", "وجد الفحص تطابقًا بين وجه البطاقة ووجه السيلفي."],
    no_match: ["الوجهان غير متطابقين", "لم يجد الفحص تطابقًا بين وجه البطاقة ووجه السيلفي."],
    unable_to_verify: ["تعذّر التحقق", "النتيجة غير حاسمة. جرّب صورتين أوضح."],
  },
  en: {
    match: ["Faces match", "The portrait on the ID matches the face in the selfie."],
    no_match: ["Faces don’t match", "The portrait on the ID and the face in the selfie don’t match."],
    unable_to_verify: ["Unable to verify", "The result is inconclusive. Try two clearer photos."],
  },
};
const captureMessages = {
  card_not_found: ["ارفع صورة للوجه الأمامي للبطاقة، ويكون الوجه والكتابة واضحين. لو بتصوّرها، خلّي الحواف الأربع ظاهرة.", "Upload a photo of the front of your ID with a clear portrait and readable text. Keep all four edges visible."],
  card_too_small: ["قرّب البطاقة مع إبقاء الحواف الأربع في الكادر.", "Move the ID closer while keeping all four edges in frame."],
  card_details_unclear: ["خلّي تفاصيل البطاقة واضحة وبعيدة عن اللمعة، وثبّت الكاميرا.", "Keep the card details clear, avoid glare, and hold the camera steady."],
  ambiguous_portrait: ["صوّر بطاقة واحدة بوضوح من ناحية الصورة الشخصية.", "Photograph the front of one ID so its portrait is clear."],
  portrait_low_resolution: ["قرّب البطاقة عشان صورة الوجه المطبوعة تبان أوضح.", "Move the ID closer so the printed portrait is clearer."],
  document_detected: ["دي صورة بطاقة. الخانة دي محتاجة سيلفي لوجهك.", "This looks like an ID photo. Take or upload a selfie that shows your face."],
  same_as_id: ["ارفع سيلفي مختلفة عن صورة البطاقة.", "Use a different photo for your selfie."],
  no_face: ["الوجه مش ظاهر بوضوح. جرّب صورة تانية.", "Your face isn’t clear in the photo. Try another photo."],
  multiple_faces: ["خلي وجهك لوحده في الكادر.", "Keep only your face in the frame."],
  face_clipped: ["خلّي الوجه كامل جوّه الكادر.", "Keep your whole face in the frame."],
  face_too_far: ["قرّب من الكاميرا وخلي الوجه واضح.", "Move closer so your face is clear."],
  face_too_small: ["قرّب الكاميرا عشان الوجه يبان بحجم كافي.", "Move the camera closer so your face fills more of the frame."],
  blurry: ["الصورة مهزوزة أو مش متظبطة. ثبّت الكاميرا وجرّب تاني.", "The photo is blurry. Hold the camera steady and try again."],
  too_dark: ["الإضاءة ضعيفة. صوّر في نور أوضح.", "The photo is too dark. Try brighter lighting."],
  too_bright: ["الصورة ساطعة زيادة. غيّر زاوية الإضاءة.", "The photo is too bright. Change the angle of the light."],
  face_glare: ["قلّل انعكاس الضوء على الوجه.", "Reduce glare on your face."],
  low_contrast: ["خلّي تفاصيل الوجه تبان في إضاءة متوازنة.", "Use even lighting so your facial features are clear."],
  face_not_frontal: ["بص مباشرة للكاميرا.", "Look directly at the camera."],
  head_tilted: ["خلّي راسك مستقيمة في الكادر.", "Keep your head straight."],
  low_face_confidence: ["ملامح الوجه مش واضحة كفاية. جرّب لقطة أوضح.", "Your facial features aren’t clear enough. Try a clearer photo."],
  alignment_failed: ["خلّي العينين وباقي الملامح ظاهرة.", "Make sure your eyes and other facial features are visible."],
  image_too_small: ["اختار صورة بدقة أعلى.", "Choose a higher-resolution photo."],
  image_dimensions_too_large: ["أبعاد الصورة كبيرة جدًا. جرّب نسخة أصغر.", "The photo’s dimensions are too large. Try a smaller copy."],
  unsupported_image_format: ["اختار صورة JPEG أو PNG ثابتة.", "Choose a still JPEG or PNG image."],
  invalid_image: ["الصورة غير قابلة للقراءة. اختار ملف تاني.", "The image can’t be read. Choose another file."],
};
const messages = {
  comparing: ["جاري مقارنة الصورتين…", "Comparing the photos…"],
  checking: ["جاري فحص الصور…", "Checking the photos…"],
  rejected: ["راجع ملاحظات الفحص لاستكمال المقارنة", "Review the photo feedback to continue"],
  ready: ["الصورتان جاهزتان للمقارنة", "Both photos are ready to compare"],
  addBoth: ["أضف الصورتين لبدء المقارنة", "Add both photos to compare them"],
  addId: ["أضف صورة البطاقة", "Add an ID photo"],
  addSelfie: ["أضف صورة السيلفي", "Add a selfie"],
  checkingPhoto: ["جاري فحص الصورة…", "Checking the photo…"],
  validPhoto: ["الصورة مناسبة للمقارنة.", "This photo is ready to compare."],
  clearerPhoto: ["جرّب صورة أوضح.", "Try a clearer photo."],
  captureUnavailable: ["خدمة الفحص غير جاهزة حاليًا. جرّب تاني بعد شوية.", "Photo checks are unavailable right now. Try again in a moment."],
  captureFailed: ["فحص الصورة فشل. حاول ترفعها تاني.", "Couldn’t check the photo. Try uploading it again."],
  captureTimedOut: ["فحص الصورة استغرق وقتًا طويلًا. حاول ترفعها تاني.", "The photo check took too long. Try uploading it again."],
  captureNetworkError: ["الاتصال بخدمة الفحص فشل. حاول ترفع الصورة تاني.", "Couldn’t reach the photo check service. Try uploading your photo again."],
  invalidPhoto: [
    (limit) => `اختار صورة JPEG أو PNG بحجم لحد ${limit} MiB.`,
    (limit) => `Choose a JPEG or PNG photo up to ${limit} MiB.`,
  ],
  grayZone: ["درجة التشابه غير كافية لاتخاذ قرار.", "The similarity score is inconclusive."],
  invalidSimilarity: ["تعذّر حساب درجة التشابه. جرّب صورتين أوضح.", "Couldn’t calculate a similarity score. Try two clearer photos."],
  emptyPhoto: ["فيه صورة فاضية.", "One of the photos is empty."],
  tooLarge: [
    (limit) => `حجم صورة واحدة أو الصورتين أكبر من الحد المسموح ${limit} MiB.`,
    (limit) => `One or both photos exceed the ${limit} MiB file size limit.`,
  ],
  unsupportedFormat: ["صيغة واحدة من الصور غير مدعومة.", "One of the photos is in an unsupported format."],
  missingPhoto: ["اتأكد إنك رفعت الصورتين.", "Make sure you’ve uploaded both photos."],
  comparisonUnavailable: ["خدمة التحقق غير جاهزة حاليًا. جرّب تاني بعد شوية.", "Verification is unavailable right now. Try again in a moment."],
  comparisonFailed: ["الطلب فشل. جرّب تاني.", "Couldn’t compare the photos. Try again."],
  comparisonTimedOut: ["المقارنة استغرقت وقتًا طويلًا. اضغط على زر المقارنة للمحاولة تاني.", "The comparison took too long. Select Compare photos to try again."],
  comparisonNetworkError: ["تعذّر الاتصال بخدمة التحقق. جرّب تاني.", "Couldn’t reach the verification service. Try again."],
};
const comparisonErrors = {
  400: "emptyPhoto",
  413: "tooLarge",
  415: "unsupportedFormat",
  422: "missingPhoto",
  503: "comparisonUnavailable",
};

function localize(options, detail) {
  const text = options?.[getLanguage() === "en" ? 1 : 0];
  return typeof text === "function" ? text(detail) : text ?? "";
}

function photoKind(input) {
  return input.name === "id_image" ? "id" : "selfie";
}

function updateReadiness() {
  const allValid = inputs.every((input) => photos.get(input.name)?.valid);
  const checking = [...photos.values()].some((photo) => photo.checking);
  const rejected = [...photos.values()].some((photo) => !photo.checking && !photo.valid);
  const missing = inputs.find((input) => !photos.has(input.name));

  button.disabled = comparing || !allValid;
  readiness.parentElement.classList.toggle("ready", allValid && !comparing);
  const key = comparing ? "comparing"
    : checking ? "checking"
    : rejected ? "rejected"
    : allValid ? "ready"
    : photos.size === 0 ? "addBoth"
    : missing?.name === "id_image" ? "addId"
    : "addSelfie";
  const message = localize(messages[key]);
  if (readiness.textContent !== message) readiness.textContent = message;
}

function renderCheck(input) {
  const checkState = photos.get(input.name)?.check;
  if (!checkState) return;
  const { state, key, detail } = checkState;
  const message = key === "captureReasons"
    ? explain(detail, photoKind(input)) || localize(messages.clearerPhoto)
    : localize(messages[key], detail);
  const check = document.getElementById(`${input.name}-check`);
  check.dataset.state = state;
  if (check.textContent !== message) check.textContent = message;
  input.setAttribute("aria-invalid", String(state === "invalid"));
}

function showCheck(input, state, key, detail) {
  photos.get(input.name).check = { state, key, detail };
  renderCheck(input);
}

function renderStatus() {
  const message = formStatus ? localize(messages[formStatus.key], formStatus.detail) : "";
  if (status.textContent !== message) status.textContent = message;
}

function showStatus(key, detail) {
  formStatus = key ? { key, detail } : undefined;
  renderStatus();
}

function showCaptureAudit(input, auditId) {
  const reference = document.getElementById(`${input.name}-audit`);
  reference.hidden = !auditId;
  reference.querySelector("bdi").textContent = auditId || "";
  diagnostics.hidden = !diagnostics.querySelector("dl > div:not([hidden])");
  if (diagnostics.hidden) diagnostics.open = false;
}

function explain(reasons, kind) {
  const priority = ["document_detected", "card_not_found", "same_as_id"];
  const codes = reasons
    .filter((reason) => reason.startsWith(`${kind}_`))
    .map((reason) => reason.slice(kind.length + 1));
  return [...new Set([...priority.filter((code) => codes.includes(code)), ...codes])]
    .slice(0, 2)
    .map((code) => localize(captureMessages[code]) || localize(messages.clearerPhoto))
    .join(" ");
}

async function validatePhoto(input, photo) {
  const kind = photoKind(input);
  const data = new FormData();
  data.set("image", photo.file);
  const timeout = setTimeout(() => photo.controller.abort(), captureTimeoutMs);
  try {
    const response = await fetch(`/capture-check/${kind}`, {
      method: "POST", body: data, signal: photo.controller.signal,
    });
    if (photos.get(input.name) !== photo) return;
    if (!response.ok) {
      showCheck(input, "invalid", response.status === 503
        ? "captureUnavailable" : "captureFailed");
      return;
    }
    const body = await response.json();
    if (photos.get(input.name) !== photo) return;
    photo.valid = body.valid === true;
    showCheck(input, photo.valid ? "valid" : "invalid", photo.valid
      ? "validPhoto" : "captureReasons", body.reasons);
    showCaptureAudit(input, body.audit_id);
  } catch (error) {
    if (photos.get(input.name) !== photo) return;
    showCheck(input, "invalid", error.name === "AbortError"
      ? "captureTimedOut" : "captureNetworkError");
  } finally {
    clearTimeout(timeout);
    photo.checking = false;
    updateReadiness();
  }
}

async function selectPhoto(input, file) {
  const preview = document.getElementById(`${input.name}-preview`);
  const previous = photos.get(input.name);
  if (previous) {
    previous.controller.abort();
    if (previous.url) URL.revokeObjectURL(previous.url);
  }

  const photo = { file, valid: false, checking: true, controller: new AbortController() };
  photos.set(input.name, photo);
  preview.removeAttribute("src");
  preview.hidden = true;
  input.required = false;
  currentResult = undefined;
  result.hidden = true;
  showStatus();
  showCaptureAudit(input, null);
  showCheck(input, "checking", "checkingPhoto");
  updateReadiness();

  const { max_image_bytes: maxImageBytes } = await uiConfig;
  if (photos.get(input.name) !== photo) return;
  if (!acceptedTypes.includes(file.type) || !file.size || file.size > maxImageBytes) {
    photo.checking = false;
    showCheck(input, "invalid", "invalidPhoto", maxImageBytes / bytesPerMiB);
    updateReadiness();
    return;
  }
  photo.url = URL.createObjectURL(file);
  preview.src = photo.url;
  preview.hidden = false;
  await validatePhoto(input, photo);
}

for (const input of inputs) {
  // The preview and cached file survive closing the picker without a selection.
  input.addEventListener("click", () => { input.value = ""; });
  input.addEventListener("change", () => {
    if (input.files[0]) selectPhoto(input, input.files[0]);
  });
}

const openCamera = cameraCapture(document.querySelector("#camera"), (field, file) => {
  const input = form.elements.namedItem(field);
  input.value = "";
  selectPhoto(input, file);
}, getLanguage);

for (const trigger of cameraButtons) {
  trigger.addEventListener("click", () => {
    openCamera(trigger.dataset.camera, trigger.dataset.facing, () => trigger.dataset.heading);
  });
}

function renderResultText(body) {
  const localizedDecisions = decisions[getLanguage()];
  const [title, message] = localizedDecisions[result.dataset.decision];
  document.querySelector("#result-title").textContent = title;
  const reason = body.reasons.includes("score_in_gray_zone") ? "grayZone"
    : body.reasons.includes("invalid_similarity") ? "invalidSimilarity" : undefined;
  document.querySelector("#result-message").textContent = reason ? localize(messages[reason]) : message;
}

function showResult(body) {
  currentResult = body;
  result.dataset.decision = Object.hasOwn(decisions.ar, body.decision) ? body.decision : "unable_to_verify";
  renderResultText(body);
  const similarity = document.querySelector("#similarity");
  similarity.hidden = !Number.isFinite(body.similarity);
  document.querySelector("#similarity-value").textContent = similarity.hidden ? "" : body.similarity.toFixed(4);
  document.querySelector("#audit-reference").hidden = !body.audit_id;
  document.querySelector("#audit-value").textContent = body.audit_id || "";
  document.querySelector("#payload").textContent = JSON.stringify(body, null, 2);
  result.querySelector("details").open = false;
  result.hidden = false;
  result.focus();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (comparing || !inputs.every((input) => photos.get(input.name)?.valid)) return;
  const data = new FormData(form);
  inputs.forEach((input) => data.set(input.name, photos.get(input.name).file));

  comparing = true;
  currentResult = undefined;
  result.hidden = true;
  showStatus();
  updateReadiness();
  const controls = [...inputs, ...cameraButtons];
  controls.forEach((control) => { control.disabled = true; });
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), comparisonTimeoutMs);
  try {
    const response = await fetch(form.action, { method: "POST", body: data, signal: controller.signal });
    if (!response.ok) {
      const { max_image_bytes: maxImageBytes } = await uiConfig;
      showStatus(comparisonErrors[response.status] ?? "comparisonFailed", maxImageBytes / bytesPerMiB);
      return;
    }
    const body = await response.json();
    for (const input of inputs) {
      const prefix = `${photoKind(input)}_`;
      if (body.reasons.some((reason) => reason.startsWith(prefix))) {
        photos.get(input.name).valid = false;
        showCheck(input, "invalid", "captureReasons", body.reasons);
      }
    }
    showResult(body);
  } catch (error) {
    showStatus(error.name === "AbortError" ? "comparisonTimedOut" : "comparisonNetworkError");
  } finally {
    clearTimeout(timeout);
    comparing = false;
    updateReadiness();
    controls.forEach((control) => { control.disabled = false; });
  }
});

window.addEventListener("idverify-languagechange", () => {
  updateReadiness();
  inputs.forEach(renderCheck);
  renderStatus();
  if (currentResult) renderResultText(currentResult);
});
updateReadiness();
