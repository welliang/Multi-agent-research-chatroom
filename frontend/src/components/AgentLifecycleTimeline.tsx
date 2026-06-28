import AlertTriangle from "lucide-react/dist/esm/icons/alert-triangle";
import BrainCircuit from "lucide-react/dist/esm/icons/brain-circuit";
import CheckCircle2 from "lucide-react/dist/esm/icons/check-circle-2";
import CircleDashed from "lucide-react/dist/esm/icons/circle-dashed";
import GitBranch from "lucide-react/dist/esm/icons/git-branch";
import Wrench from "lucide-react/dist/esm/icons/wrench";
import { useRef } from "react";
import { DUR, EASE_ENTRANCE, MOTION_OK, gsap, useGSAP } from "../anim/gsap";
import type { AgentLifecycleEvent } from "../types";

type Props = {
  events: AgentLifecycleEvent[];
  active?: boolean;
};

const VISIBLE_EVENT_LIMIT = 6;

export function AgentLifecycleTimeline({ events, active = false }: Props) {
  const listRef = useRef<HTMLOListElement | null>(null);
  const animatedRef = useRef<Set<string>>(new Set());

  // Grow the timeline event-by-event: only rows whose event_id hasn't animated
  // yet get revealed (dot pops, row rises). Keyed on event_id — never on token
  // deltas — so streaming appends animate once and never re-fire.
  useGSAP(
    () => {
      const list = listRef.current;
      if (!list) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        const fresh: HTMLElement[] = [];
        list.querySelectorAll<HTMLElement>(".agent-event[data-event-id]").forEach((el) => {
          const id = el.dataset.eventId;
          if (id && !animatedRef.current.has(id)) {
            animatedRef.current.add(id);
            fresh.push(el);
          }
        });
        if (!fresh.length) {
          return;
        }
        gsap.from(fresh, { autoAlpha: 0, y: 8, duration: DUR.base, stagger: 0.05, ease: EASE_ENTRANCE });
        const freshDots = fresh.map((el) => el.querySelector(".agent-event-dot")).filter(Boolean) as Element[];
        if (freshDots.length) {
          gsap.from(freshDots, { scale: 0.4, transformOrigin: "50% 50%", duration: DUR.base, stagger: 0.05, ease: "back.out(2)" });
        }
      });
    },
    { dependencies: [events.length], scope: listRef }
  );

  if (!events.length) {
    return null;
  }
  const visibleEvents = events.slice(-VISIBLE_EVENT_LIMIT);
  const hiddenCount = Math.max(events.length - visibleEvents.length, 0);
  const lastEvent = events[events.length - 1];

  return (
    <section className={active ? "agent-timeline is-active" : "agent-timeline"} aria-label="Agent 执行过程">
      <header className="agent-timeline-header">
        <span className="agent-timeline-state">
          <TimelineIcon type={lastEvent.type} />
          <span>{lastEvent.label}</span>
        </span>
        <span className="agent-timeline-clock">{formatMs(lastEvent.at_ms)}</span>
      </header>
      <ol className="agent-timeline-list" ref={listRef}>
        {hiddenCount > 0 ? (
          <li className="agent-event is-muted">
            <span className="agent-event-dot" aria-hidden="true" />
            <span>{hiddenCount} 个早期事件已收起</span>
          </li>
        ) : null}
        {visibleEvents.map((event) => (
          <li className={`agent-event event-${event.type}`} key={event.event_id} data-event-id={event.event_id}>
            <span className="agent-event-dot" aria-hidden="true" />
            <div>
              <div className="agent-event-main">
                <span>{event.label}</span>
                <time>{formatMs(event.at_ms)}</time>
              </div>
              {event.detail ? <p>{event.detail}</p> : null}
              {event.provider || event.model ? (
                <small>
                  {[event.provider, event.api_mode, event.model].filter(Boolean).join(" · ")}
                </small>
              ) : null}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

function TimelineIcon({ type }: { type: string }) {
  if (type === "completed") {
    return <CheckCircle2 size={14} aria-hidden="true" />;
  }
  if (type === "failed") {
    return <AlertTriangle size={14} aria-hidden="true" />;
  }
  if (type.startsWith("tool_")) {
    return <Wrench size={14} aria-hidden="true" />;
  }
  if (type === "reasoning") {
    return <GitBranch size={14} aria-hidden="true" />;
  }
  if (type === "thinking") {
    return <BrainCircuit size={14} aria-hidden="true" />;
  }
  return <CircleDashed size={14} aria-hidden="true" />;
}

function formatMs(value: number) {
  if (!Number.isFinite(value) || value < 0) {
    return "0.0s";
  }
  return `${(value / 1000).toFixed(1)}s`;
}
