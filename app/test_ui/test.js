const form = document.querySelector("#verification-form");
const status = document.querySelector("#status");
const result = document.querySelector("#result");
const button = form.querySelector("button");
const inputs = [...form.querySelectorAll('input[type="file"]')];
const decisions = {
  match: "الوجهان متطابقان",
  no_match: "الوجهان غير متطابقين",
  unable_to_verify: "تعذّر التحقق",
};

for (const input of inputs) {
  const preview = input.parentElement.querySelector("img");
  let previewUrl;
  input.addEventListener("change", () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    const [file] = input.files;
    previewUrl = file && URL.createObjectURL(file);
    preview.hidden = !previewUrl;
    if (previewUrl) preview.src = previewUrl;
    else preview.removeAttribute("src");
    result.hidden = true;
    status.textContent = "";
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  result.hidden = true;
  const files = inputs.map((input) => input.files[0]);
  if (files.some((file) => !file || !["image/jpeg", "image/png"].includes(file.type))) {
    status.textContent = "اختار صورتين بصيغة JPEG أو PNG.";
    return;
  }
  if (files.some((file) => !file.size || file.size > 10 * 1024 * 1024)) {
    status.textContent = "لازم كل صورة يكون حجمها أكبر من صفر وبحد أقصى 10 MiB.";
    return;
  }

  const data = new FormData(form);
  button.disabled = true;
  inputs.forEach((input) => { input.disabled = true; });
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
  }
});
