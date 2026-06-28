import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { CustomEase } from "gsap/CustomEase";
import { SplitText } from "gsap/SplitText";
import { useEffect, useState, type RefObject } from "react";

// Register plugins once.
gsap.registerPlugin(useGSAP, CustomEase, SplitText);

// Signature easing curves — mirrored in theme.css as --ease-* cubic-beziers so
// CSS transitions and GSAP tweens share the exact same "weight". Heavy decel
// with a long settle reads as deliberate / high-end vs. the stock power2.out.
CustomEase.create("app-entrance", "M0,0 C0.16,1 0.3,1 1,1");
CustomEase.create("app-exit", "M0,0 C0.4,0 1,1 1,1");
CustomEase.create("app-emphasized", "M0,0 C0.2,0 0,1 1,1");

export const EASE_ENTRANCE = "app-entrance";
export const EASE_EXIT = "app-exit";
export const EASE_EMPHASIZED = "app-emphasized";

// Project-wide durations (seconds). enter = base/slow, exit = fast.
export const DUR = { micro: 0.1, fast: 0.18, base: 0.28, slow: 0.42, enter: 0.55 } as const;

gsap.defaults({ ease: EASE_ENTRANCE, duration: DUR.enter });

// Media query strings for gsap.matchMedia(). Heavy effects should only register
// under MOTION_OK (and DESKTOP where relevant) so reduced-motion is a clean no-op.
export const MOTION_OK = "(prefers-reduced-motion: no-preference)";
export const DESKTOP = "(min-width: 1024px)";

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Enter animation for modals: fade the backdrop, lift the dialog in.
 * Scope ref is the `.modal-backdrop` element; its first child is the dialog.
 * Registered via matchMedia so it auto-reverts and never runs under reduced-motion.
 */
export function useModalEnter(scopeRef: RefObject<HTMLElement | null>) {
  useGSAP(
    () => {
      const root = scopeRef.current;
      if (!root) {
        return;
      }
      const dialog = root.firstElementChild;
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        const tl = gsap.timeline();
        tl.from(root, { autoAlpha: 0, duration: DUR.base });
        if (dialog) {
          tl.from(dialog, { y: 18, scale: 0.985, autoAlpha: 0, duration: DUR.slow, ease: EASE_ENTRANCE }, "<0.04");
        }
      });
    },
    { scope: scopeRef }
  );
}

/**
 * Full enter/exit lifecycle for a modal. Keeps the dialog mounted long enough to
 * play an exit when `open` flips to false, then signals removal via the returned
 * boolean. Parent toggles `open` from anywhere (backdrop / X / Esc) — no need to
 * route every close path. `size` differentiates lift distance (big vs small).
 * Scope ref is the `.modal-backdrop`; its first child is the dialog.
 */
export function useModalTransition(
  scopeRef: RefObject<HTMLElement | null>,
  open: boolean,
  size: "small" | "large" = "small"
): boolean {
  const [render, setRender] = useState(open);

  useEffect(() => {
    if (open) {
      setRender(true);
    }
  }, [open]);

  useGSAP(
    () => {
      const root = scopeRef.current;
      if (!root) {
        return;
      }
      const dialog = root.firstElementChild;
      const lift = size === "large" ? 26 : 16;

      if (open) {
        const mm = gsap.matchMedia();
        mm.add(MOTION_OK, () => {
          const tl = gsap.timeline();
          tl.from(root, { autoAlpha: 0, duration: DUR.base });
          if (dialog) {
            tl.from(
              dialog,
              { y: lift, scale: 0.985, autoAlpha: 0, duration: DUR.slow, ease: EASE_ENTRANCE },
              "<0.04"
            );
          }
        });
        return;
      }

      // Closing: play exit, then unmount. Reduced-motion → unmount immediately.
      if (prefersReducedMotion()) {
        setRender(false);
        return;
      }
      const tl = gsap.timeline({ onComplete: () => setRender(false) });
      if (dialog) {
        tl.to(dialog, { y: 12, scale: 0.985, autoAlpha: 0, duration: DUR.fast, ease: EASE_EXIT }, 0);
      }
      tl.to(root, { autoAlpha: 0, duration: DUR.fast }, 0.05);
    },
    { dependencies: [open], scope: scopeRef }
  );

  return render;
}

export { gsap, useGSAP, SplitText };
