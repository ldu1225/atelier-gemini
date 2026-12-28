// Replaced automatically by GET /extension.zip when PUBLIC_APP_URL is configured.
// If loading this folder directly as an unpacked extension, replace with your deployed HTTPS URL (no trailing slash).
const APP = "https://YOUR_CLOUD_RUN_URL";
const frame = document.getElementById("app");
let ready = false;
let delivering = false;
let queued = false;

async function deliver() {
  if (!ready) return;
  if (delivering) {
    queued = true;
    return;
  }
  delivering = true;
  try {
    do {
      queued = false;
      const { pending } = await chrome.storage.session.get("pending");
      if (!pending) break;
      const deliveredAt = pending.at;
      if (frame.contentWindow) {
        frame.contentWindow.postMessage({ type: "atelier:import", ...pending }, APP);
      }
      const latest = await chrome.storage.session.get("pending");
      if (latest.pending && latest.pending.at === deliveredAt) {
        await chrome.storage.session.remove("pending");
      } else if (latest.pending) {
        queued = true;
      }
    } while (queued);
  } finally {
    delivering = false;
  }
}

addEventListener("message", async (e) => {
  if (e.origin !== APP || e.source !== frame.contentWindow || !e.data) return;
  if (e.data.type === "atelier:ready") {
    ready = true;
    deliver();
  } else if (e.data.type === "atelier:capture-active") {
    try {
      const res = await chrome.runtime.sendMessage({ type: "atelier:capture-active" });
      if (frame.contentWindow) {
        if (res && res.ok && res.pending) {
          frame.contentWindow.postMessage({ type: "atelier:import", ...res.pending }, APP);
        } else {
          frame.contentWindow.postMessage({ type: "atelier:import", shot: "", url: "", title: "", page: "" }, APP);
        }
      }
    } catch {
      if (frame.contentWindow) {
        frame.contentWindow.postMessage({ type: "atelier:import", shot: "", url: "", title: "", page: "" }, APP);
      }
    }
  }
});

chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "session" && changes.pending && changes.pending.newValue) {
    deliver();
  }
});

chrome.runtime.onMessage.addListener((msg) => {
  if (msg && msg.type === "atelier:pending") {
    deliver();
  }
});

frame.addEventListener("load", () => {
  if (!ready && frame.contentWindow) {
    frame.contentWindow.postMessage({ type: "atelier:ping" }, APP);
  }
});

frame.src = `${APP}/`;
