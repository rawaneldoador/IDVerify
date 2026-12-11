const MAX_CAPTURE_EDGE = 1920;

export function cameraCapture(dialog, onCapture) {
  const video = dialog.querySelector("video");
  const title = dialog.querySelector("h2");
  const status = dialog.querySelector("#camera-status");
  const captureButton = dialog.querySelector("#take-photo");
  let active;

  function stopCamera() {
    active?.stream?.getTracks().forEach((track) => track.stop());
    active = undefined;
    video.srcObject = null;
    captureButton.disabled = true;
  }

  dialog.addEventListener("close", () => {
    if (!dialog.open) stopCamera();
  });
  window.addEventListener("pagehide", () => {
    stopCamera();
    if (dialog.open) dialog.close();
  });

  captureButton.addEventListener("click", () => {
    const request = active;
    if (!request?.stream || !video.videoWidth || !video.videoHeight) return;
    captureButton.disabled = true;
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, MAX_CAPTURE_EDGE / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    const context = canvas.getContext("2d");
    if (!context) {
      status.textContent = "المتصفح مش قادر يحفظ لقطة الكاميرا.";
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (active !== request || !dialog.open) return;
      if (!blob) {
        status.textContent = "التقاط الصورة فشل. جرّب تاني.";
        captureButton.disabled = false;
        return;
      }
      onCapture(request.field, new File([blob], `${request.field}.jpg`, { type: blob.type }));
      stopCamera();
      dialog.close();
    }, "image/jpeg", 0.92);
  });

  return async function openCamera(field, facingMode, heading) {
    if (dialog.open) return;
    stopCamera();
    title.textContent = heading;
    dialog.showModal();
    if (!navigator.mediaDevices?.getUserMedia) {
      status.textContent = "الكاميرا تحتاج localhost أو HTTPS. تقدر ترفع صورة من جهازك.";
      return;
    }

    const request = { field };
    active = request;
    status.textContent = "جاري فتح الكاميرا…";
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: facingMode }, width: { ideal: 1920 }, height: { ideal: 1080 } },
      });
      if (active !== request || !dialog.open) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      request.stream = stream;
      video.srcObject = stream;
      await video.play();
      if (active === request && dialog.open) {
        captureButton.disabled = false;
        status.textContent = "";
      }
    } catch (error) {
      if (active !== request || !dialog.open) return;
      stopCamera();
      status.textContent = error.name === "NotAllowedError"
        ? "اسمح للمتصفح بالوصول للكاميرا، أو ارفع صورة من جهازك."
        : "الكاميرا مش متاحة. تقدر ترفع صورة من جهازك.";
    }
  };
}
