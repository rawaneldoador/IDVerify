import { cameraCapture } from "./camera.js";

const form = document.querySelector("#verification-form");
const status = document.querySelector("#status");
const result = document.querySelector("#result");
const button = form.querySelector('button[type="submit"]');
const inputs = [...form.querySelectorAll('input[type="file"]')];
const cameraButtons = [...form.querySelectorAll("[data-camera]")];
const photos = new Map();
let comparing = false;
const decisions = {
  match: "الوجهان متطابقان",
  no_match: "الوجهان غير متطابقين",
  unable_to_verify: "تعذّر التحقق",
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

function refreshButton() {
  button.disabled = comparing || !inputs.every((input) => photos.get(input.name)?.valid);
}

function showCheck(input, state, text, auditId = null) {
  const check = document.getElementById(`${input.name}-check`);
  check.dataset.state = state;
  check.textContent = text;
  if (auditId) {
    const reference = document.createElement("small");
    reference.className = "capture-audit";
    reference.append("رقم الفحص: ");
    const id = document.createElement("bdi");
    id.textContent = auditId;
    reference.append(id);
    check.append(reference);
  }
  input.setAttribute("aria-invalid", String(state === "invalid"));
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
  showCheck(input, "checking", "جاري فحص الصورة…");
  try {
    const response = await fetch(`/capture-check/${kind}`, {
      method: "POST", body: data, signal: photo.controller.signal,
    });
    if (photos.get(input.name) !== photo) return;
    if (!response.ok) {
      showCheck(input, "invalid", response.status === 503
        ? "الموديل مش جاهز حاليًا." : "فحص الصورة فشل. اختار صورة تانية.");
      return;
    }
    const body = await response.json();
    if (photos.get(input.name) !== photo) return;
    photo.valid = body.valid;
    showCheck(input, body.valid ? "valid" : "invalid", body.valid
      ? "الصورة مناسبة للمقارنة." : explain(body.reasons, kind) || "جرّب صورة أوضح.", body.audit_id);
  } catch (error) {
    if (error.name !== "AbortError" && photos.get(input.name) === photo) {
      showCheck(input, "invalid", "الاتصال بخدمة الفحص فشل. اختار الصورة تاني.");
    }
  } finally {
    refreshButton();
  }
}

function selectPhoto(input, file) {
  const preview = document.getElementById(`${input.name}-preview`);
  const previous = photos.get(input.name);
  if (previous) {
    previous.controller.abort();
    URL.revokeObjectURL(previous.url);
  }
  if (file) {
    const url = URL.createObjectURL(file);
    const photo = { file, url, valid: false, controller: new AbortController() };
    photos.set(input.name, photo);
    preview.src = url;
    if (!["image/jpeg", "image/png"].includes(file.type) || !file.size || file.size > 10 * 1024 * 1024) {
      showCheck(input, "invalid", "اختار صورة JPEG أو PNG بحجم لحد 10 MiB.");
    } else {
      validatePhoto(input, photo);
    }
  } else {
    photos.delete(input.name);
    preview.removeAttribute("src");
    showCheck(input, "", "");
  }
  preview.hidden = !file;
  input.required = !file;
  result.hidden = true;
  status.textContent = "";
  refreshButton();
}

for (const input of inputs) {
  input.addEventListener("change", () => selectPhoto(input, input.files[0]));
}

const openCamera = cameraCapture(document.querySelector("#camera"), (field, file) => {
  const input = form.elements.namedItem(field);
  input.value = "";
  selectPhoto(input, file);
});

for (const trigger of cameraButtons) {
  trigger.addEventListener("click", () => {
    openCamera(trigger.dataset.camera, trigger.dataset.facing, trigger.textContent);
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  result.hidden = true;
  if (comparing || !inputs.every((input) => photos.get(input.name)?.valid)) return;
  const files = inputs.map((input) => photos.get(input.name)?.file);
  if (files.some((file) => !file || !["image/jpeg", "image/png"].includes(file.type))) {
    status.textContent = "اختار صورتين بصيغة JPEG أو PNG.";
    return;
  }
  if (files.some((file) => !file.size || file.size > 10 * 1024 * 1024)) {
    status.textContent = "لازم كل صورة يكون حجمها أكبر من صفر وبحد أقصى 10 MiB.";
    return;
  }

  const data = new FormData(form);
  inputs.forEach((input, index) => { data.set(input.name, files[index]); });
  comparing = true;
  refreshButton();
  inputs.forEach((input) => { input.disabled = true; });
  cameraButtons.forEach((trigger) => { trigger.disabled = true; });
  status.textContent = "جاري المقارنة…";
  try {
    const response = await fetch(form.action, { method: "POST", body: data });
    if (!response.ok) {
      const messages = {
        400: "فيه صورة فاضية.",
        413: "حجم الصور أكبر من الحد المسموح.",
        415: "صيغة واحدة من الصور غير مدعومة.",
        422: "اتأكد إنك رفعت الصورتين.",
        503: "الموديل مش جاهز. اتأكد إن ملفات الأوزان موجودة.",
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
    document.querySelector("#result-title").textContent = decisions[body.decision] ?? body.decision;
    const similarity = document.querySelector("#similarity");
    similarity.hidden = typeof body.similarity !== "number";
    similarity.textContent = similarity.hidden ? "" : `درجة التشابه: ${body.similarity.toFixed(4)}`;
    const audit = document.querySelector("#audit-reference");
    audit.hidden = !body.audit_id;
    audit.textContent = body.audit_id ? `رقم سجل المراجعة: ${body.audit_id}` : "";
    document.querySelector("#payload").textContent = JSON.stringify(body, null, 2);
    result.hidden = false;
    status.textContent = "المقارنة خلصت.";
  } catch {
    status.textContent = "تعذّر الاتصال بخدمة التحقق.";
  } finally {
    comparing = false;
    refreshButton();
    inputs.forEach((input) => { input.disabled = false; });
    cameraButtons.forEach((trigger) => { trigger.disabled = false; });
  }
});
