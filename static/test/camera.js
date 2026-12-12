const MAX_CAPTURE_EDGE = 1920;
const PREVIEW_TIMEOUT_MS = 10_000;
const cameraMessages = {
  ar: {
    opening: "جاري فتح الكاميرا…",
    restoring: "جاري استعادة الكاميرا…",
    saving: "جاري حفظ الصورة…",
    interrupted: "الكاميرا توقّفت. اقفل النافذة وجرّب تاني، أو ارفع صورة من جهازك.",
    captureFailed: "حفظ الصورة فشل. جرّب تلتقطها تاني، أو اقفل النافذة وارفع صورة من جهازك.",
    insecure: "الكاميرا محتاجة HTTPS أو localhost. اقفل النافذة وارفع صورة من جهازك.",
    unsupported: "الكاميرا مش متاحة في المتصفح ده. اقفل النافذة وارفع صورة من جهازك.",
    denied: "اسمح للمتصفح بالوصول للكاميرا، أو اقفل النافذة وارفع صورة من جهازك.",
    unavailable: "الكاميرا مش متاحة. اقفل النافذة وجرّب تاني، أو ارفع صورة من جهازك.",
  },
  en: {
    opening: "Opening the camera…",
    restoring: "Reconnecting to the camera…",
    saving: "Saving the photo…",
    interrupted: "The camera stopped. Close this window and try again, or upload a photo from your device.",
    captureFailed: "Couldn’t save the photo. Try taking it again, or close this window and upload a photo.",
    insecure: "Camera access requires HTTPS or localhost. Close this window to upload a photo from your device.",
    unsupported: "Camera access is unavailable in this browser. Close this window to upload a photo from your device.",
    denied: "Allow camera access in your browser, or close this window and upload a photo from your device.",
    unavailable: "The camera is unavailable. Close this window and try again, or upload a photo from your device.",
  },
};

function stopStream(stream) {
  stream.getTracks().forEach((track) => track.stop());
}

export function cameraCapture(dialog, onCapture, getLanguage = () => "ar") {
  const video = dialog.querySelector("video");
  const title = dialog.querySelector("h2");
  const status = dialog.querySelector("#camera-status");
  const captureButton = dialog.querySelector("#take-photo");
  let active;
  let heading;
  let statusKey;

  function renderStatus() {
    const message = cameraMessages[getLanguage()]?.[statusKey] ?? "";
    if (status.textContent !== message) status.textContent = message;
  }

  function showStatus(key) {
    statusKey = key;
    renderStatus();
  }

  function renderHeading() {
    title.textContent = typeof heading === "function" ? heading() : heading;
  }

  function stopCamera() {
    const request = active;
    active = undefined;
    clearTimeout(request?.previewTimer);
    request?.listeners.abort();
    if (request?.stream) stopStream(request.stream);
    video.srcObject = null;
    captureButton.disabled = true;
  }

  function isCurrent(request) {
    return active === request && dialog.open && !document.hidden;
  }

  function failCamera(key) {
    stopCamera();
    showStatus(key);
  }

  function hasLiveFrame(request) {
    return request.stream && video.srcObject === request.stream && request.started
      && !request.waiting && !video.paused && !video.error && !video.ended
      && video.readyState >= video.HAVE_CURRENT_DATA && video.videoWidth > 0 && video.videoHeight > 0
      && request.track.readyState === "live" && !request.track.muted;
  }

  function syncPreview(request) {
    if (!request || !isCurrent(request) || !request.stream) return;
    if (video.error || video.ended || request.track.readyState === "ended") {
      failCamera("interrupted");
      return;
    }
    const ready = hasLiveFrame(request);
    captureButton.disabled = !ready || request.encoding;
    if (ready) {
      clearTimeout(request.previewTimer);
      request.previewTimer = undefined;
      request.wasReady = true;
      showStatus(request.encoding ? "saving" : request.captureError);
      return;
    }

    if (request.previewTimer === undefined) {
      request.previewTimer = setTimeout(() => {
        if (!isCurrent(request)) return;
        if (hasLiveFrame(request)) syncPreview(request);
        else failCamera("interrupted");
      }, PREVIEW_TIMEOUT_MS);
    }
    showStatus(request.wasReady ? "restoring" : "opening");
  }

  for (const event of ["loadeddata", "canplay", "resize", "pause", "emptied", "ended", "error"]) {
    video.addEventListener(event, () => syncPreview(active));
  }
  for (const event of ["waiting", "playing"]) {
    video.addEventListener(event, () => {
      if (!active?.stream || video.srcObject !== active.stream) return;
      active.waiting = event === "waiting";
      syncPreview(active);
    });
  }
  dialog.addEventListener("close", () => {
    if (!dialog.open) stopCamera();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && active) failCamera("interrupted");
  });
  window.addEventListener("idverify-languagechange", () => {
    if (!dialog.open) return;
    renderHeading();
    renderStatus();
  });
  window.addEventListener("pagehide", () => {
    stopCamera();
    if (dialog.open) dialog.close();
  });

  captureButton.addEventListener("click", () => {
    const request = active;
    if (!request || !isCurrent(request) || request.encoding) return;
    if (!hasLiveFrame(request)) {
      syncPreview(request);
      return;
    }

    request.encoding = true;
    request.captureError = undefined;
    syncPreview(request);

    function captureFailed() {
      request.encoding = false;
      request.captureError = "captureFailed";
      syncPreview(request);
    }

    try {
      const canvas = document.createElement("canvas");
      const scale = Math.min(1, MAX_CAPTURE_EDGE / Math.max(video.videoWidth, video.videoHeight));
      canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
      canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
      const context = canvas.getContext("2d");
      if (!context) {
        captureFailed();
        return;
      }
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      canvas.toBlob((blob) => {
        if (!isCurrent(request)) return;
        if (!blob?.size || blob.type !== "image/jpeg") {
          captureFailed();
          return;
        }

        let file;
        try {
          file = new File([blob], `${request.field}.jpg`, { type: blob.type });
        } catch {
          captureFailed();
          return;
        }
        stopCamera();
        dialog.close();
        onCapture(request.field, file);
      }, "image/jpeg", 0.92);
    } catch {
      captureFailed();
    }
  });

  return async function openCamera(field, facingMode, nextHeading) {
    if (dialog.open || document.hidden) return;
    stopCamera();
    heading = nextHeading;
    renderHeading();
    dialog.dataset.facing = facingMode;
    showStatus("opening");
    dialog.showModal();

    if (window.isSecureContext === false) {
      showStatus("insecure");
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      showStatus("unsupported");
      return;
    }

    const request = { field, encoding: false, listeners: new AbortController() };
    active = request;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: facingMode }, width: { ideal: 1920 }, height: { ideal: 1080 } },
      });
      if (!isCurrent(request)) {
        stopStream(stream);
        return;
      }
      request.stream = stream;
      [request.track] = stream.getVideoTracks();
      if (!request.track || request.track.readyState !== "live") {
        failCamera("interrupted");
        return;
      }

      const options = { signal: request.listeners.signal };
      for (const event of ["ended", "mute", "unmute"]) {
        request.track.addEventListener(event, () => syncPreview(request), options);
      }
      video.srcObject = stream;
      syncPreview(request);
      await video.play();
      request.started = true;
      syncPreview(request);
    } catch (error) {
      if (!isCurrent(request)) return;
      failCamera(error?.name === "NotAllowedError" && !request.stream ? "denied" : "unavailable");
    }
  };
}
