import { cameraCapture } from "./camera.js";

const form = document.querySelector("#verification-form");
const status = document.querySelector("#status");
const result = document.querySelector("#result");
const button = form.querySelector("button");
const inputs = [...form.querySelectorAll('input[type="file"]')];
const cameraButtons = [...form.querySelectorAll("[data-camera]")];
const photos = new Map();
const decisions = {
  match: "الوجهان متطابقان",
  no_match: "الوجهان غير متطابقين",
  unable_to_verify: "تعذّر التحقق",
};

function selectPhoto(input, file) {
  const preview = document.getElementById(`${input.name}-preview`);
  const previous = photos.get(input.name);
  if (previous) URL.revokeObjectURL(previous.url);
  if (file) {
    const url = URL.createObjectURL(file);
    photos.set(input.name, { file, url });
    preview.src = url;
  } else {
    photos.delete(input.name);
    preview.removeAttribute("src");
  }
  preview.hidden = !file;
  input.required = !file;
  result.hidden = true;
  status.textContent = "";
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
  button.disabled = true;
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
    document.querySelector("#result-title").textContent = decisions[body.decision] ?? body.decision;
    const similarity = document.querySelector("#similarity");
    similarity.hidden = typeof body.similarity !== "number";
    similarity.textContent = similarity.hidden ? "" : `درجة التشابه: ${body.similarity.toFixed(4)}`;
    document.querySelector("#payload").textContent = JSON.stringify(body, null, 2);
    result.hidden = false;
    status.textContent = "المقارنة خلصت.";
  } catch {
    status.textContent = "تعذّر الاتصال بخدمة التحقق.";
  } finally {
    button.disabled = false;
    inputs.forEach((input) => { input.disabled = false; });
    cameraButtons.forEach((trigger) => { trigger.disabled = false; });
  }
});
