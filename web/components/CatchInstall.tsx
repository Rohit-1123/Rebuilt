"use client";

export type InstallPrompt = Event & { prompt: () => Promise<unknown> };
export let installPrompt: InstallPrompt | undefined;

// The browser offers installation once, soon after load, so catch it here for the More screen to use.
if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    installPrompt = e as InstallPrompt;
  });
}

export default function CatchInstall() {
  return null;
}
