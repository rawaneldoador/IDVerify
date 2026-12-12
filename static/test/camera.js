const MAX_CAPTURE_EDGE = 1920;
const PREVIEW_TIMEOUT_MS = 10_000;
const cameraMessages = {
  ar: {
    opening: "جاري فتح الكاميرا…",
    switching: "جاري تبديل الكاميرا…",
    restoring: "جاري استعادة الكاميرا…",
    saving: "جاري حفظ الصورة…",
    switchUnavailable: "تعذّر تبديل الكاميرا. تقدر تكمّل التصوير بالكاميرا المتاحة.",
    interrupted: "الكاميرا توقّفت. اقفل النافذة وجرّب تاني، أو ارفع صورة من جهازك.",
    captureFailed: "حفظ الصورة فشل. جرّب تلتقطها تاني، أو اقفل النافذة وارفع صورة من جهازك.",
    insecure: "الكاميرا محتاجة HTTPS أو localhost. اقفل النافذة وارفع صورة من جهازك.",
    unsupported: "الكاميرا مش متاحة في المتصفح ده. اقفل النافذة وارفع صورة من جهازك.",
    denied: "اسمح للمتصفح بالوصول للكاميرا، أو اقفل النافذة وارفع صورة من جهازك.",
    unavailable: "الكاميرا مش متاحة. اقفل النافذة وجرّب تاني، أو ارفع صورة من جهازك.",
  },
  en: {
    opening: "Opening the camera…",
    switching: "Switching cameras…",
    restoring: "Reconnecting to the camera…",
    saving: "Saving the photo…",
    switchUnavailable: "Couldn’t switch cameras. You can still take a photo with the available camera.",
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
  const switchButton = dialog.querySelector("#switch-camera");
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
    delete dialog.dataset.facing;
    captureButton.disabled = true;
    switchButton.disabled = true;
  }

  function isCurrent(request) {
    return active === request && dialog.open && !document.hidden;
  }

  function failCamera(key) {
    stopCamera();
    showStatus(key);
  }

  function handleCameraError(request, key) {
    if (!isCurrent(request)) return;
    if (request.switchFrom) {
      const { facingMode, deviceId } = request.switchFrom;
      void startCamera(request.field, facingMode, { restoreDevice: deviceId, restoring: true });
    } else {
      failCamera(key);
    }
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
      handleCameraError(request, "interrupted");
      return;
    }
    const ready = hasLiveFrame(request);
    captureButton.disabled = !ready || request.encoding;
    switchButton.disabled = captureButton.disabled || !request.canSwitch;
    if (ready) {
      clearTimeout(request.previewTimer);
      request.previewTimer = undefined;
      request.wasReady = true;
      request.switchFrom = undefined;
      showStatus(request.encoding ? "saving" : request.captureError || request.notice);
      return;
    }

    if (request.previewTimer === undefined) {
      request.previewTimer = setTimeout(() => {
        if (!isCurrent(request)) return;
        if (hasLiveFrame(request)) syncPreview(request);
        else handleCameraError(request, "interrupted");
      }, PREVIEW_TIMEOUT_MS);
    }
    showStatus(request.wasReady ? "restoring" : request.openingStatus);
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

  switchButton.addEventListener("click", () => {
    const request = active;
    if (!request || !isCurrent(request) || switchButton.disabled || !hasLiveFrame(request)) return;
    const facingMode = request.facingMode === "user" ? "environment" : "user";
    const switchFrom = { facingMode: request.facingMode, deviceId: request.deviceId };
    void startCamera(request.field, facingMode, { switchFrom });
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

  async function startCamera(field, facingMode, { switchFrom, restoreDevice, restoring } = {}) {
    stopCamera();
    const openingStatus = switchFrom ? "switching" : restoring ? "restoring" : "opening";
    const request = {
      field, switchFrom, openingStatus, encoding: false,
      notice: restoring ? "switchUnavailable" : undefined,
      listeners: new AbortController(),
    };
    active = request;
    showStatus(openingStatus);

    try {
      const mediaDevices = navigator.mediaDevices;
      const supported = mediaDevices.getSupportedConstraints?.();
      request.canSwitch = !supported || supported.facingMode === true;
      const constraints = {
        facingMode: switchFrom ? { exact: facingMode } : { ideal: facingMode },
        width: { ideal: 1920 },
        height: { ideal: 1080 },
      };
      if (restoreDevice) constraints.deviceId = { ideal: restoreDevice };
      const stream = await mediaDevices.getUserMedia({ audio: false, video: constraints });
      if (!isCurrent(request)) {
        stopStream(stream);
        return;
      }
      request.stream = stream;
      [request.track] = stream.getVideoTracks();
      if (!request.track || request.track.readyState !== "live") {
        handleCameraError(request, "interrupted");
        return;
      }

      const settings = request.track.getSettings?.() ?? {};
      if (switchFrom && (settings.facingMode
        ? settings.facingMode !== facingMode
        : settings.deviceId && settings.deviceId === switchFrom.deviceId)) {
        handleCameraError(request, "unavailable");
        return;
      }
      request.facingMode = settings.facingMode || facingMode;
      request.deviceId = settings.deviceId;
      dialog.dataset.facing = request.facingMode;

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
      handleCameraError(request, error?.name === "NotAllowedError" && !request.stream ? "denied" : "unavailable");
    }
  }

  return async function openCamera(field, facingMode, nextHeading) {
    if (dialog.open || document.hidden) return;
    stopCamera();
    heading = nextHeading;
    renderHeading();
    dialog.dataset.field = field;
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

    await startCamera(field, facingMode);
  };
}
