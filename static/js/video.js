export function toDeviceCoords(videoEl, evt, resolution) {
  const rect = videoEl.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return null;
  const w = videoEl.naturalWidth || resolution.width || 1280;
  const h = videoEl.naturalHeight || resolution.height || 720;
  const scale = Math.min(rect.width / w, rect.height / h);
  if (scale <= 0) return null;
  const offsetX = (rect.width - w * scale) / 2;
  const offsetY = (rect.height - h * scale) / 2;
  const x = Math.round((evt.clientX - rect.left - offsetX) / scale);
  const y = Math.round((evt.clientY - rect.top - offsetY) / scale);
  return {
    x: Math.max(0, Math.min(w - 1, x)),
    y: Math.max(0, Math.min(h - 1, y)),
  };
}

export function bindVideoRemoteControl(videoEl, canControl, getResolution, postJson) {
  let dragStart = null;
  videoEl.addEventListener("dragstart", (e) => e.preventDefault());
  videoEl.addEventListener("pointerdown", (e) => {
    if (!canControl()) return;
    e.preventDefault();
    if (videoEl.setPointerCapture) {
      try {
        videoEl.setPointerCapture(e.pointerId);
      } catch {}
    }
    dragStart = toDeviceCoords(videoEl, e, getResolution());
  });
  videoEl.addEventListener("pointercancel", () => {
    dragStart = null;
  });
  videoEl.addEventListener("pointerup", async (e) => {
    if (!dragStart || !canControl()) return;
    const end = toDeviceCoords(videoEl, e, getResolution());
    const start = dragStart;
    dragStart = null;
    if (!end) return;
    const dist = Math.hypot(end.x - start.x, end.y - start.y);
    if (dist < 12) {
      await postJson("/api/tap", end);
    } else {
      await postJson("/api/swipe", {
        x1: start.x,
        y1: start.y,
        x2: end.x,
        y2: end.y,
        duration: 300,
      });
    }
  });
}
