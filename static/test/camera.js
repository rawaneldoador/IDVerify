const MAX_CAPTURE_EDGE = 1920;
const PREVIEW_TIMEOUT_MS = 10_000;
const OPENING = "جاري فتح الكاميرا…";
const RETRY = "اقفل النافذة وجرّب تاني، أو ارفع صورة من جهازك.";
const INTERRUPTED = `الكاميرا توقّفت. ${RETRY}`;

function stopStream(stream) {
  stream.getTracks().forEach((track) => track.stop());
}

export function cameraCapture(dialog, onCapture) {
  const video = dialog.querySelector("video");
  const title = dialog.querySelector("h2");
  const status = dialog.querySelector("#camera-status");
  const captureButton = dialog.querySelector("#take-photo");
  let active;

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

  function failCamera(message) {
    stopCamera();
    status.textContent = message;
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
      failCamera(INTERRUPTED);
      return;
    }
    const ready = hasLiveFrame(request);
    captureButton.disabled = !ready || request.encoding;
    if (ready) {
      clearTimeout(request.previewTimer);
      request.previewTimer = undefined;
      request.wasReady = true;
      status.textContent = request.encoding
        ? "جاري حفظ الصورة…" : request.captureError || "";
      return;
    }

    if (request.previewTimer === undefined) {
      request.previewTimer = setTimeout(() => {
        if (!isCurrent(request)) return;
        if (hasLiveFrame(request)) syncPreview(request);
        else failCamera(INTERRUPTED);
      }, PREVIEW_TIMEOUT_MS);
    }
    status.textContent = request.wasReady ? "جاري استعادة الكاميرا…" : OPENING;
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
    if (document.hidden && active) failCamera(INTERRUPTED);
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
    request.captureError = "";
    syncPreview(request);

    function captureFailed() {
      request.encoding = false;
      request.captureError = "حفظ الصورة فشل. جرّب تلتقطها تاني، أو اقفل النافذة وارفع صورة من جهازك.";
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

  return async function openCamera(field, facingMode, heading) {
    if (dialog.open || document.hidden) return;
    stopCamera();
    title.textContent = heading;
    dialog.dataset.facing = facingMode;
    status.textContent = OPENING;
    dialog.showModal();

    if (window.isSecureContext === false) {
      status.textContent = "الكاميرا محتاجة HTTPS أو localhost. اقفل النافذة وارفع صورة من جهازك.";
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      status.textContent = "الكاميرا مش متاحة في المتصفح ده. اقفل النافذة وارفع صورة من جهازك.";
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
        failCamera(INTERRUPTED);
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
      failCamera(error?.name === "NotAllowedError" && !request.stream
        ? "اسمح للمتصفح بالوصول للكاميرا، أو اقفل النافذة وارفع صورة من جهازك."
        : `الكاميرا مش متاحة. ${RETRY}`);
    }
  };
}
