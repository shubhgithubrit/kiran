// This file lets the SAME frontend be served two different ways:
//   1. Normally, FastAPI (backend/main.py) serves this frontend itself
//      (local dev, or the single Render deployment) — same origin, so no
//      override is needed.
//   2. On Vercel, only these static files are deployed (Vercel can't host
//      the persistent WebSocket backend), so the page must reach out to the
//      real backend running on Render instead.
window.KIRAN_CONFIG = (() => {
  const RENDER_BACKEND = "https://kiran-qkpu.onrender.com";
  const isVercel = window.location.hostname.endsWith(".vercel.app");
  return {
    backendOrigin: isVercel ? RENDER_BACKEND : window.location.origin,
  };
})();
