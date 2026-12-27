import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { HighlightEvent, Project, ReelPlan, ReelRole } from "../types";
import ReelPlanFields from "./ReelPlanFields";
import { Panel, Spinner } from "./ui";

type Person = { name: string; batting: number; bowling: number };

const ROLES: { id: ReelRole; label: string }[] = [
  { id: "batting", label: "Batting" },
  { id: "bowling", label: "Bowling" },
  { id: "both", label: "Both" },
];

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
const isBoundary = (event: HighlightEvent) => event.kind === "six" || event.kind === "four";

/** A player's moments: batting is the sixes and fours they hit, bowling the wickets they took. As cricreel/highlights/pick.py. */
function momentsOf(events: HighlightEvent[], name: string, role: ReelRole) {
  return events.filter(
    (event) =>
      (role !== "bowling" && isBoundary(event) && same(event.player, name)) ||
      (role !== "batting" && event.kind === "wicket" && same(event.bowler, name)),
  );
}

/** Everyone with a moment to their name, the busiest first. */
function peopleIn(events: HighlightEvent[]): Person[] {
  const found = new Map<string, Person>();
  const row = (name: string) => {
    const key = name.trim().toLowerCase();
    if (!found.has(key)) found.set(key, { name: name.trim(), batting: 0, bowling: 0 });
    return found.get(key)!;
  };
  for (const event of events) {
    if (isBoundary(event) && event.player.trim()) row(event.player).batting += 1;
    if (event.kind === "wicket" && event.bowler.trim()) row(event.bowler).bowling += 1;
  }
  return [...found.values()].sort((a, b) => b.batting + b.bowling - (a.batting + a.bowling) || a.name.localeCompare(b.name));
}

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const tally = (person: Person) =>
  [person.batting ? count(person.batting, "boundary", "boundaries") : "", person.bowling ? count(person.bowling, "wicket", "wickets") : ""]
    .filter(Boolean)
    .join(", ");

/**
 * One player's reel, made in one go. Choose the player and whether it is their
 * batting, their bowling or both; their moments are cut, joined in match order
 * and given the song. Any other reel is ticked by hand in the list below.
 */
export default function PlayerReel({
  project,
  events,
  busy,
  starting,
  onMake,
}: {
  project: Project;
  events: HighlightEvent[];
  busy: boolean;
  starting: boolean;
  onMake: (plan: ReelPlan) => void;
}) {
  const people = useMemo(() => peopleIn(events), [events]);
  const [name, setName] = useState("");
  const [role, setRole] = useState<ReelRole>("both");
  const [plan, setPlan] = useState<{ seconds: number; song: string }>({ seconds: 0, song: "" });
  const person = people.find((row) => row.name === name);
  const has = (id: ReelRole) => !!person && (id === "batting" ? person.batting > 0 : id === "bowling" ? person.bowling > 0 : person.batting > 0 && person.bowling > 0);

  // A player with only wickets has no batting reel: the choice follows what they have.
  useEffect(() => {
    if (person && !has(role)) setRole(person.batting && person.bowling ? "both" : person.batting ? "batting" : "bowling");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [name]);

  if (!people.length) return null;
  // A moment timed only to a window is left out of the reel unless it is all there is, as the server does.
  const all = person ? momentsOf(events, person.name, role) : [];
  const sure = all.filter((event) => event.confidence !== "window");
  const theirs = sure.length ? sure : all;
  const seconds = theirs.reduce((sum, event) => sum + (event.end - event.start), 0);

  return (
    <Panel>
      <div className="row between">
        <div>
          <h2>A player's reel</h2>
          <p className="soft" style={{ margin: "4px 0 0" }}>
            Choose a player and their moments are cut, joined in match order and given the song, in one go.
          </p>
        </div>
        {project.merged ? <Link className="btn sm secondary" to={`/app/match/${project.id}/reel`}>Open the reel</Link> : null}
      </div>
      <div className="plan" style={{ marginTop: 16 }}>
        <label className="field">
          <span>Player</span>
          <select value={name} disabled={busy} onChange={(event) => setName(event.target.value)}>
            <option value="">Choose a player</option>
            {people.map((row) => (
              <option key={row.name} value={row.name}>
                {row.name} · {tally(row)}
              </option>
            ))}
          </select>
        </label>
        {person ? (
          <div className="plan-row">
            <span>Reel of their</span>
            <div className="chips" role="group" aria-label="Reel of their">
              {ROLES.map((row) => (
                <button key={row.id} type="button" className={role === row.id ? "on" : ""} aria-pressed={role === row.id} disabled={busy || !has(row.id)} onClick={() => setRole(row.id)}>
                  {row.label}
                </button>
              ))}
            </div>
          </div>
        ) : null}
        {person ? <ReelPlanFields plan={plan} disabled={busy} onChange={setPlan} /> : null}
      </div>
      {person ? (
        <div className="row" style={{ marginTop: 16 }}>
          <button type="button" className="btn" disabled={busy || !theirs.length} onClick={() => onMake({ player: person.name, role, ...plan })}>
            {starting ? (<><Spinner />Starting</>) : "Make the reel"}
          </button>
          <span className="soft">
            {count(theirs.length, "moment", "moments")}, about {Math.round(seconds)}s
            {plan.seconds && seconds > plan.seconds ? `: the best that fit in ${plan.seconds}s` : ""}.
            {all.length > theirs.length ? ` ${all.length - theirs.length} left out: the time is only approximate.` : ""}
            {project.merged ? " This replaces the reel that is there." : ""}
          </span>
        </div>
      ) : null}
    </Panel>
  );
}
