import { clockShort } from "../../lib/time";
import type { HighlightEvent } from "../../types";

const KIND: Record<string, string> = { wicket: "OUT", six: "SIX", four: "FOUR" };
const DOUBT: Record<string, string> = { window: "time approximate", unsure: "check this one" };

type EventRowProps = {
  event: HighlightEvent;
  busy: boolean;
  onJump: (start: number) => void;
  onAccept: (eventId: string) => void;
};

export default function EventRow({ event, busy, onJump, onAccept }: EventRowProps) {
  const doubt = DOUBT[event.confidence];
  return (
    <li className="event-row">
      <button type="button" className="event" onClick={() => onJump(event.start)}>
        <span className={`kind kind-${event.kind}`}>{KIND[event.kind] ?? event.kind}</span>
        <strong>{event.caption || event.player || "Moment"}</strong>
        <i>
          {event.over ? `ov ${event.over} · ` : ""}
          {clockShort(event.start)} · score {event.score.toFixed(0)}
          {doubt ? <b className="doubt"> · {doubt}</b> : null}
        </i>
      </button>
      <button type="button" onClick={() => onAccept(event.id)} disabled={busy}>
        Accept
      </button>
    </li>
  );
}
