import { cameraCapture } from "./camera.js";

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
const maxImageBytes = 10 * 1024 * 1024;
const captureTimeoutMs = 30_000;
const comparisonTimeoutMs = 60_000;
let comparing = false;
const decisions = {
  match: ["تطابق الوجهان", "وجد الفحص تطابقًا بين وجه البطاقة ووجه السيلفي."],
  no_match: ["الوجهان غير متطابقين", "لم يجد الفحص تطابقًا بين وجه البطاقة ووجه السيلفي."],
  unable_to_verify: ["تعذّر التحقق", "النتيجة غير حاسمة. جرّب صورتين أوضح."],
};
const captureMessages = {
  card_not_found: "ارفع صورة للوجه الأمامي للبطاقة، ويكون الوجه والكتابة واضحين. لو بتصوّرها، خلّي الحواف الأربع ظاهرة.",
  card_too_small: "قرّب البطاقة مع إبقاء الحواف الأربع في الكادر.",
  card_details_unclear: "خلّي تفاصيل البطاقة واضحة وبعيدة عن اللمعة، وثبّت الكاميرا.",
  ambiguous_portrait: "صوّر بطاقة واحدة بوضوح من ناحية الصورة الشخصية.",
  portrait_low_resolution: "قرّب البطاقة عشان صورة الوجه المطبوعة تبان أوضح.",
  document_detected: "دي صورة بطاقة. الخانة دي محتاجة سيلفي لوجهك.",
  same_as_id: "ارفع سيلفي مختلفة عن صورة البطاقة.",
  no_face: "الوجه مش ظاهر بوضوح. جرّب صورة تانية.",
  multiple_faces: "خلي وجهك لوحده في الكادر.",
  face_clipped: "خلّي الوجه كامل جوّه الكادر.",
  face_too_far: "قرّب من الكاميرا وخلي الوجه واضح.",
  face_too_small: "قرّب الكاميرا عشان الوجه يبان بحجم كافي.",
  blurry: "الصورة مهزوزة أو مش متظبطة. ثبّت الكاميرا وجرّب تاني.",
  too_dark: "الإضاءة ضعيفة. صوّر في نور أوضح.",
  too_bright: "الصورة ساطعة زيادة. غيّر زاوية الإضاءة.",
  face_glare: "قلّل انعكاس الضوء على الوجه.",
  low_contrast: "خلّي تفاصيل الوجه تبان في إضاءة متوازنة.",
  face_not_frontal: "بص مباشرة للكاميرا.",
  head_tilted: "خلّي راسك مستقيمة في الكادر.",
  low_face_confidence: "ملامح الوجه مش واضحة كفاية. جرّب لقطة أوضح.",
  alignment_failed: "خلّي العينين وباقي الملامح ظاهرة.",
  image_too_small: "اختار صورة بدقة أعلى.",
  image_dimensions_too_large: "أبعاد الصورة كبيرة جدًا. جرّب نسخة أصغر.",
  unsupported_image_format: "اختار صورة JPEG أو PNG ثابتة.",
  invalid_image: "الصورة غير قابلة للقراءة. اختار ملف تاني.",
};

function updateReadiness() {
  const allValid = inputs.every((input) => photos.get(input.name)?.valid);
  const checking = [...photos.values()].some((photo) => photo.checking);
  const rejected = [...photos.values()].some((photo) => !photo.checking && !photo.valid);
  const missing = inputs.find((input) => !photos.has(input.name));

  button.disabled = comparing || !allValid;
  readiness.parentElement.classList.toggle("ready", allValid && !comparing);
  const message = comparing ? "جاري مقارنة الصورتين…"
    : checking ? "جاري فحص الصور…"
    : rejected ? "راجع ملاحظات الفحص لاستكمال المقارنة"
    : allValid ? "الصورتان جاهزتان للمقارنة"
    : photos.size === 0 ? "أضف الصورتين لبدء المقارنة"
    : missing.name === "id_image" ? "أضف صورة البطاقة"
    : "أضف صورة السيلفي";
  if (readiness.textContent !== message) readiness.textContent = message;
}

function showCheck(input, state, message) {
  const check = document.getElementById(`${input.name}-check`);
  check.dataset.state = state;
  check.textContent = message;
  input.setAttribute("aria-invalid", String(state === "invalid"));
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
    .slice(0, 2).map((code) => captureMessages[code] ?? "جرّب صورة أوضح.").join(" ");
}

async function validatePhoto(input, photo) {
  const kind = input.name === "id_image" ? "id" : "selfie";
  const data = new FormData();
  data.set("image", photo.file);
  photo.checking = true;
  showCheck(input, "checking", "جاري فحص الصورة…");
  const timeout = setTimeout(() => photo.controller.abort(), captureTimeoutMs);
  try {
    const response = await fetch(`/capture-check/${kind}`, {
      method: "POST", body: data, signal: photo.controller.signal,
    });
    if (photos.get(input.name) !== photo) return;
    if (!response.ok) {
      showCheck(input, "invalid", response.status === 503
        ? "خدمة الفحص غير جاهزة حاليًا. جرّب تاني بعد شوية."
        : "فحص الصورة فشل. حاول ترفعها تاني.");
      return;
    }
    const body = await response.json();
    if (photos.get(input.name) !== photo) return;
    photo.valid = body.valid === true;
    showCheck(input, photo.valid ? "valid" : "invalid", photo.valid
      ? "الصورة مناسبة للمقارنة." : explain(body.reasons, kind) || "جرّب صورة أوضح.");
    showCaptureAudit(input, body.audit_id);
  } catch (error) {
    if (photos.get(input.name) !== photo) return;
    showCheck(input, "invalid", error.name === "AbortError"
      ? "فحص الصورة استغرق وقتًا طويلًا. حاول ترفعها تاني."
      : "الاتصال بخدمة الفحص فشل. حاول ترفع الصورة تاني.");
  } finally {
    clearTimeout(timeout);
    photo.checking = false;
    updateReadiness();
  }
}

function selectPhoto(input, file) {
  const preview = document.getElementById(`${input.name}-preview`);
  const previous = photos.get(input.name);
  if (previous) {
    previous.controller.abort();
    if (previous.url) URL.revokeObjectURL(previous.url);
  }

  const supported = acceptedTypes.includes(file.type) && file.size > 0 && file.size <= maxImageBytes;
  const url = supported ? URL.createObjectURL(file) : null;
  const photo = { file, url, valid: false, checking: false, controller: new AbortController() };
  photos.set(input.name, photo);
  if (url) preview.src = url;
  else preview.removeAttribute("src");
  preview.hidden = !url;
  input.required = false;
  result.hidden = true;
  status.textContent = "";
  showCaptureAudit(input, null);

  if (supported) validatePhoto(input, photo);
  else showCheck(input, "invalid", "اختار صورة JPEG أو PNG بحجم لحد 10 MiB.");
  updateReadiness();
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
});

for (const trigger of cameraButtons) {
  trigger.addEventListener("click", () => {
    openCamera(trigger.dataset.camera, trigger.dataset.facing, trigger.dataset.heading);
  });
}

function showResult(body) {
  const [title, message] = Object.hasOwn(decisions, body.decision)
    ? decisions[body.decision] : decisions.unable_to_verify;
  const decision = Object.hasOwn(decisions, body.decision) ? body.decision : "unable_to_verify";
  result.dataset.decision = decision;
  document.querySelector("#result-title").textContent = title;
  document.querySelector("#result-message").textContent = body.reasons.includes("score_in_gray_zone")
    ? "درجة التشابه غير كافية لاتخاذ قرار." : message;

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
  result.hidden = true;
  status.textContent = "";
  updateReadiness();
  const controls = [...inputs, ...cameraButtons];
  controls.forEach((control) => { control.disabled = true; });
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), comparisonTimeoutMs);
  try {
    const response = await fetch(form.action, { method: "POST", body: data, signal: controller.signal });
    if (!response.ok) {
      const messages = {
        400: "فيه صورة فاضية.",
        413: "حجم الصور أكبر من الحد المسموح.",
        415: "صيغة واحدة من الصور غير مدعومة.",
        422: "اتأكد إنك رفعت الصورتين.",
        503: "خدمة التحقق غير جاهزة حاليًا. جرّب تاني بعد شوية.",
      };
      status.textContent = messages[response.status] ?? "الطلب فشل. جرّب تاني.";
      return;
    }
    const body = await response.json();
    for (const [index, kind] of ["id", "selfie"].entries()) {
      const explanation = explain(body.reasons, kind);
      if (explanation) {
        photos.get(inputs[index].name).valid = false;
        showCheck(inputs[index], "invalid", explanation);
      }
    }
    showResult(body);
  } catch (error) {
    status.textContent = error.name === "AbortError"
      ? "المقارنة استغرقت وقتًا طويلًا. اضغط على زر المقارنة للمحاولة تاني."
      : "تعذّر الاتصال بخدمة التحقق. جرّب تاني.";
  } finally {
    clearTimeout(timeout);
    comparing = false;
    updateReadiness();
    controls.forEach((control) => { control.disabled = false; });
  }
});
