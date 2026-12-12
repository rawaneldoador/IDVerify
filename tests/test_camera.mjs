import assert from "node:assert/strict";
import { test } from "node:test";
import { cameraCapture } from "../static/test/camera.js";

const jpeg = new Blob(["frame"], { type: "image/jpeg" });

function deferred() {
  let resolve;
  const promise = new Promise((complete) => { resolve = complete; });
  return { promise, resolve };
}

function makeStream() {
  const track = Object.assign(new EventTarget(), {
    readyState: "live",
    muted: false,
    stopCalls: 0,
    stop() {
      this.stopCalls++;
      this.readyState = "ended";
    },
  });
  return { track, getTracks: () => [track], getVideoTracks: () => [track] };
}

function setup(t, getLanguage) {
  const video = Object.assign(new EventTarget(), {
    HAVE_CURRENT_DATA: 2,
    readyState: 1,
    videoWidth: 2400,
    videoHeight: 1200,
    paused: true,
    srcObject: null,
    async play() { this.paused = false; },
  });
  const title = { textContent: "" };
  const status = { textContent: "" };
  const button = Object.assign(new EventTarget(), { disabled: true });
  const elements = { video, h2: title, "#camera-status": status, "#take-photo": button };
  const dialog = Object.assign(new EventTarget(), {
    open: false,
    dataset: {},
    querySelector: (selector) => elements[selector],
    showModal() { this.open = true; },
    close() {
      this.open = false;
      this.dispatchEvent(new Event("close"));
    },
  });

  const drawings = [];
  const encodes = [];
  const canvas = {
    getContext: () => ({ drawImage: (...args) => drawings.push(args) }),
    toBlob: (callback, type, quality) => encodes.push({ callback, type, quality }),
  };
  const document = Object.assign(new EventTarget(), {
    hidden: false,
    createElement(tag) {
      assert.equal(tag, "canvas");
      return canvas;
    },
  });
  const window = Object.assign(new EventTarget(), { isSecureContext: true });
  const stream = makeStream();
  const requests = [];
  const navigator = {
    mediaDevices: {
      async getUserMedia(constraints) {
        requests.push(constraints);
        return stream;
      },
    },
  };
  for (const [name, value] of Object.entries({ document, window, navigator })) {
    const previous = Object.getOwnPropertyDescriptor(globalThis, name);
    Object.defineProperty(globalThis, name, { configurable: true, value });
    t.after(() => {
      if (previous) Object.defineProperty(globalThis, name, previous);
      else delete globalThis[name];
    });
  }
  const captures = [];
  const openCamera = cameraCapture(dialog, (...args) => captures.push(args), getLanguage);
  t.after(() => dialog.close());

  return {
    document, window, navigator, stream, requests, title, status, button, dialog, canvas, drawings,
    encodes, captures, video, openCamera,
    openReady: async () => {
      await openCamera("id_image", "environment", "ID");
      video.readyState = 2;
      video.dispatchEvent(new Event("loadeddata"));
      assert.equal(button.disabled, false);
    },
    click: () => button.dispatchEvent(new Event("click")),
  };
}

test("waits for a current frame and captures the untransformed video as one resized JPEG", async (t) => {
  const camera = setup(t);
  await camera.openCamera("selfie_image", "user", "Selfie");
  assert.equal(camera.title.textContent, "Selfie");
  assert.equal(camera.dialog.dataset.facing, "user");
  assert.deepEqual(camera.requests, [{
    audio: false,
    video: { facingMode: { ideal: "user" }, width: { ideal: 1920 }, height: { ideal: 1080 } },
  }]);
  camera.click();
  assert.equal(camera.button.disabled, true);
  assert.equal(camera.drawings.length, 0);

  camera.video.readyState = 2;
  camera.video.dispatchEvent(new Event("loadeddata"));
  assert.equal(camera.button.disabled, false);
  camera.click();
  camera.click();
  assert.equal(camera.button.disabled, true);
  assert.deepEqual(camera.drawings, [[camera.video, 0, 0, 1920, 960]]);
  assert.equal(camera.encodes.length, 1);
  const [{ callback, type, quality }] = camera.encodes;
  assert.equal(type, "image/jpeg");
  assert.equal(quality, 0.92);

  callback(jpeg);
  const [[field, file]] = camera.captures;
  assert.equal(field, "selfie_image");
  assert.equal(file.name, "selfie_image.jpg");
  assert.equal(file.type, "image/jpeg");
  assert.equal(file.size, jpeg.size);
  assert.equal(camera.stream.track.stopCalls, 1);
  assert.equal(camera.video.srcObject, null);
  assert.equal(camera.dialog.open, false);
});

test("stops a stale camera permission result after the dialog closes and reopens", async (t) => {
  const camera = setup(t);
  const pending = deferred();
  const stale = makeStream();
  camera.navigator.mediaDevices.getUserMedia = () => pending.promise;
  const oldRequest = camera.openCamera("id_image", "environment", "ID");
  camera.dialog.close();

  camera.navigator.mediaDevices.getUserMedia = async () => camera.stream;
  await camera.openCamera("selfie_image", "user", "Selfie");
  pending.resolve(stale);
  await oldRequest;
  assert.equal(stale.track.stopCalls, 1);
  assert.equal(camera.stream.track.stopCalls, 0);
  assert.equal(camera.video.srcObject, camera.stream);
  assert.equal(camera.dialog.open, true);
});

test("drops an encoded frame after cancel and reopen", async (t) => {
  const camera = setup(t);
  await camera.openReady();
  camera.click();
  camera.dialog.close();
  const replacement = makeStream();
  camera.navigator.mediaDevices.getUserMedia = async () => replacement;
  await camera.openCamera("selfie_image", "user", "Selfie");
  camera.encodes[0].callback(jpeg);
  assert.equal(camera.captures.length, 0);
  assert.equal(camera.video.srcObject, replacement);
  assert.equal(camera.dialog.open, true);
});

test("disables capture during mute or stalled playback and releases an ended stream", async (t) => {
  const camera = setup(t);
  await camera.openReady();
  camera.stream.track.muted = true;
  camera.stream.track.dispatchEvent(new Event("mute"));
  camera.click();
  assert.equal(camera.button.disabled, true);
  assert.equal(camera.drawings.length, 0);

  camera.stream.track.muted = false;
  camera.stream.track.dispatchEvent(new Event("unmute"));
  assert.equal(camera.button.disabled, false);
  camera.video.dispatchEvent(new Event("waiting"));
  assert.equal(camera.button.disabled, true);
  camera.video.dispatchEvent(new Event("playing"));
  assert.equal(camera.button.disabled, false);

  camera.stream.track.readyState = "ended";
  camera.stream.track.dispatchEvent(new Event("ended"));
  assert.equal(camera.button.disabled, true);
  assert.equal(camera.video.srcObject, null);
  assert.equal(camera.dialog.open, true);
  assert.match(camera.status.textContent, /ارفع صورة/);
});

test("releases the stream and drops in-progress encoding when the page goes to the background", async (t) => {
  const camera = setup(t);
  await camera.openReady();
  camera.click();
  camera.document.hidden = true;
  camera.document.dispatchEvent(new Event("visibilitychange"));
  camera.document.hidden = false;
  camera.encodes[0].callback(jpeg);
  assert.equal(camera.stream.track.stopCalls, 1);
  assert.equal(camera.video.srcObject, null);
  assert.equal(camera.captures.length, 0);
  assert.equal(camera.button.disabled, true);
  assert.match(camera.status.textContent, /ارفع صورة/);
  camera.window.dispatchEvent(new Event("pagehide"));
  assert.equal(camera.dialog.open, false);
});

test("releases the camera when the attached preview never produces a usable frame", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const camera = setup(t);
  await camera.openCamera("id_image", "environment", "ID");
  t.mock.timers.tick(10_000);
  assert.equal(camera.stream.track.stopCalls, 1);
  assert.equal(camera.video.srcObject, null);
  assert.equal(camera.button.disabled, true);
  assert.match(camera.status.textContent, /ارفع صورة/);
});

test("offers upload fallback when permissions, secure context, camera support, or playback fail", async (t) => {
  const camera = setup(t);
  const { getUserMedia } = camera.navigator.mediaDevices;
  const attempts = [
    () => { camera.window.isSecureContext = false; },
    () => {
      camera.window.isSecureContext = true;
      camera.navigator.mediaDevices = undefined;
    },
    () => {
      camera.navigator.mediaDevices = {
        async getUserMedia() { throw new DOMException("Denied", "NotAllowedError"); },
      };
    },
    () => {
      camera.navigator.mediaDevices.getUserMedia = getUserMedia;
      camera.video.play = async () => { throw new DOMException("Failed", "AbortError"); };
    },
  ];
  for (const prepare of attempts) {
    prepare();
    await camera.openCamera("id_image", "environment", "ID");
    assert.equal(camera.video.srcObject, null);
    assert.equal(camera.button.disabled, true);
    assert.equal(camera.dialog.open, true);
    assert.match(camera.status.textContent, /ارفع صورة/);
    camera.dialog.close();
  }
  assert.equal(camera.stream.track.stopCalls, 1);
});

test("allows another capture after drawing or JPEG encoding fails", async (t) => {
  const camera = setup(t);
  await camera.openReady();
  const { getContext, toBlob } = camera.canvas;
  camera.canvas.getContext = () => null;
  camera.click();
  assert.equal(camera.button.disabled, false);

  camera.canvas.getContext = () => ({
    drawImage() { throw new DOMException("Frame unavailable", "InvalidStateError"); },
  });
  camera.click();
  assert.equal(camera.button.disabled, false);

  camera.canvas.getContext = getContext;
  camera.canvas.toBlob = () => { throw new DOMException("Encode failed", "SecurityError"); };
  camera.click();
  assert.equal(camera.button.disabled, false);

  camera.canvas.toBlob = toBlob;
  for (const blob of [null, new Blob(["PNG"], { type: "image/png" }), new Blob([], { type: "image/jpeg" })]) {
    camera.click();
    camera.encodes.at(-1).callback(blob);
    assert.equal(camera.button.disabled, false);
  }
  assert.match(camera.status.textContent, /حفظ الصورة فشل/);
  assert.equal(camera.captures.length, 0);

  camera.click();
  camera.encodes.at(-1).callback(jpeg);
  assert.equal(camera.captures.length, 1);
});

test("retranslates camera status and heading without making another camera request", async (t) => {
  let language = "ar";
  const camera = setup(t, () => language);
  const pending = deferred();
  camera.navigator.mediaDevices.getUserMedia = () => {
    camera.requests.push("camera");
    return pending.promise;
  };
  const heading = () => language === "ar" ? "التقط سيلفي" : "Take a selfie";
  const open = camera.openCamera("selfie_image", "user", heading);
  assert.equal(camera.title.textContent, "التقط سيلفي");
  assert.equal(camera.status.textContent, "جاري فتح الكاميرا…");

  language = "en";
  camera.window.dispatchEvent(new Event("idverify-languagechange"));
  assert.equal(camera.title.textContent, "Take a selfie");
  assert.equal(camera.status.textContent, "Opening the camera…");

  pending.resolve(camera.stream);
  await open;
  camera.video.readyState = 2;
  camera.video.dispatchEvent(new Event("loadeddata"));
  camera.click();
  assert.equal(camera.status.textContent, "Saving the photo…");
  camera.encodes[0].callback(null);
  assert.match(camera.status.textContent, /Couldn’t save/);

  language = "ar";
  camera.window.dispatchEvent(new Event("idverify-languagechange"));
  assert.match(camera.status.textContent, /حفظ الصورة فشل/);
  assert.equal(camera.requests.length, 1);
  assert.equal(camera.video.srcObject, camera.stream);
  assert.equal(camera.button.disabled, false);
});
