import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import type { HighlightEvent, Project, ReelCut, ReelPlan, ReelRole } from "../types";
import ReelPlanFields from "./ReelPlanFields";
import { Panel, Spinner } from "./ui";

type Person = { name: string; batting: number; bowling: number; fielding: number };

const ROLES: { id: ReelRole; label: string }[] = [
  { id: "batting", label: "Batting" },
  { id: "bowling", label: "Bowling" },
  { id: "fielding", label: "Fielding" },
  { id: "both", label: "All" },
];

/** A reel cut the plain way. Telling the editor how to cut it changes these. */
const PLAIN: ReelCut = {
  kinds: [], dismissals: [], drop: [], rectify: [], trim: {}, order: "match", catches: "wide", captions: "tag", fade: false, pace: "normal",
  sound: "both", edit: "plain",
};

/** What is written on each clip. Only what happened: nobody's name. */
const WORDS: { id: ReelCut["captions"]; label: string }[] = [
  { id: "tag", label: "4 / 6 / OUT" },
  { id: "none", label: "Nothing" },
];

/** How loud the cut is. */
const EDITS: { id: ReelCut["edit"]; label: string; says: string }[] = [
  { id: "plain", label: "Plain", says: "The cricket, with 4, 6 or OUT on it." },
  { id: "crazy", label: "Crazy", says: "An opening card, short clips, a flash and SIX! on each ball, a replay at the end." },
];

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
const isBoundary = (event: HighlightEvent) => event.kind === "six" || event.kind === "four";

/**
 * A player's moments: batting is the sixes and fours they hit, bowling the wickets they took, fielding the catches,
 * stumpings and run outs that were theirs. Then what the cut keeps of them. As cricreel/highlights/pick.py.
 */
function momentsOf(events: HighlightEvent[], name: string, role: ReelRole, cut: ReelCut) {
  const bat = role === "batting" || role === "both";
  const bowl = role === "bowling" || role === "both";
  const field = role === "fielding" || role === "both";
  return events.filter(
    (event) =>
      ((bat && isBoundary(event) && same(event.player, name)) ||
        (bowl && event.kind === "wicket" && same(event.bowler, name)) ||
        (field && event.kind === "wicket" && !!event.fielder && same(event.fielder, name))) &&
      (!cut.kinds.length || cut.kinds.includes(event.kind)) &&
      (!cut.dismissals.length || event.kind !== "wicket" || (event.how !== "" && cut.dismissals.includes(event.how))) &&
      !cut.drop.includes(event.id),
  );
}

/** Everyone with a moment to their name, the busiest first. */
function peopleIn(events: HighlightEvent[]): Person[] {
  const found = new Map<string, Person>();
  const row = (name: string) => {
    const key = name.trim().toLowerCase();
    if (!found.has(key)) found.set(key, { name: name.trim(), batting: 0, bowling: 0, fielding: 0 });
    return found.get(key)!;
  };
  for (const event of events) {
    if (isBoundary(event) && event.player.trim()) row(event.player).batting += 1;
    if (event.kind === "wicket" && event.bowler.trim()) row(event.bowler).bowling += 1;
    if (event.kind === "wicket" && event.fielder?.trim()) row(event.fielder).fielding += 1;
  }
  const total = (person: Person) => person.batting + person.bowling + person.fielding;
  return [...found.values()].sort((a, b) => total(b) - total(a) || a.name.localeCompare(b.name));
}

const KIND = { wicket: "wickets", six: "sixes", four: "fours", other: "other moments" };

/** What the editor set beyond the page's own choices, a few words each. Empty when it set nothing. */
function cutWords(cut: ReelCut): string[] {
  return [
    cut.kinds.length ? `Only ${cut.kinds.map((kind) => KIND[kind]).join(" and ")}` : "",
    cut.dismissals.length ? `Only ${cut.dismissals.map((how) => how.replace(/_/g, " ")).join(", ")}` : "",
    cut.drop.length ? `${cut.drop.length} left out` : "",
    cut.rectify.includes("all") ? "Every clip looked at again" : cut.rectify.length ? `${count(cut.rectify.length, "clip", "clips")} looked at again` : "",
    Object.keys(cut.trim).length ? `${count(Object.keys(cut.trim).length, "clip", "clips")} trimmed` : "",
    cut.order === "best_first" ? "Best first" : cut.order === "best_last" ? "Building to the best" : "",
    cut.catches === "pitch" ? "Catches stay on the pitch" : "",
    cut.fade ? "Fades" : "",
    cut.pace === "tight" ? "Cut tight" : "",
    cut.sound === "music" ? "Song only" : cut.sound === "match" ? "Match sound only" : "",
  ].filter(Boolean);
}

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const tally = (person: Person) =>
  [
    person.batting ? count(person.batting, "boundary", "boundaries") : "",
    person.bowling ? count(person.bowling, "wicket", "wickets") : "",
    person.fielding ? `${person.fielding} in the field` : "",
  ]
    .filter(Boolean)
    .join(", ");

/**
 * One player's reel, made in one go. Choose the player and whether it is their
 * batting, their bowling, their fielding or all of it; their moments are cut,
 * joined and given the song. How it is cut can be said in words: the editor
 * turns them into the same choices, reads them back, and nothing is built until
 * the reel is made. Any other reel is ticked by hand in the list below.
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
  const [cut, setCut] = useState<ReelCut>(PLAIN);
  const [words, setWords] = useState("");
  const [asking, setAsking] = useState(false);
  // The words the choices were last set from. Words typed since are read when the reel is made.
  const [read, setRead] = useState("");
  // What the editor last said: the plan read back, what it cannot do, or why it could not be asked.
  const [heard, setHeard] = useState<{ said: string; cannot: string[]; trouble: string } | null>(null);
  const person = people.find((row) => row.name === name);
  const sides = person ? [person.batting, person.bowling, person.fielding].filter(Boolean).length : 0;
  const has = (id: ReelRole) => !!person && (id === "both" ? sides > 1 : person[id] > 0);

  // A player with only wickets has no batting reel: the choice follows what they have.
  useEffect(() => {
    if (person && !has(role)) setRole(sides > 1 ? "both" : person.batting ? "batting" : person.bowling ? "bowling" : "fielding");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [name]);

  if (!people.length) return null;
  // A moment timed only to a window is left out of the reel unless it is all there is, as the server does.
  const all = person ? momentsOf(events, person.name, role, cut) : [];
  const sure = all.filter((event) => event.confidence !== "window");
  const theirs = sure.length ? sure : all;
  const seconds = theirs.reduce((sum, event) => sum + (event.end - event.start), 0);
  const extras = cutWords(cut);
  const whole = (): ReelPlan => ({ player: person?.name ?? "", role, ...plan, ...cut });

  /** Has the editor read the words and set the choices from them. Gives the plan, or null if it could not be made. */
  async function ask(): Promise<ReelPlan | null> {
    setAsking(true);
    setHeard(null);
    try {
      const answer = await api.planReel(project.id, words.trim(), whole());
      const { player, role: theirRole, seconds: length, song, ...theirCut } = answer.plan;
      const known = people.find((row) => same(row.name, player));
      if (known) setName(known.name);
      setRole(theirRole);
      setPlan({ seconds: length, song });
      setCut(theirCut);
      setRead(words.trim());
      setHeard({ said: known ? answer.said : "", cannot: answer.cannot, trouble: known ? "" : "Choose a player, and the reel is cut this way." });
      return known ? { ...answer.plan, player: known.name } : null;
    } catch (error) {
      setHeard({ said: "", cannot: [], trouble: error instanceof Error ? error.message : "The editor could not be asked." });
      return null;
    } finally {
      setAsking(false);
    }
  }

  /** Makes the reel. Words that have not been read yet are read first, so typing them and making the reel is enough. */
  async function make() {
    const unread = words.trim() && words.trim() !== read;
    const made = unread ? await ask() : whole();
    if (!made) return;
    onMake(made);
    // Looking at the clips again is done once, for this reel. The next reel is not asked to do it again.
    if (made.rectify.length) setCut((now) => ({ ...now, rectify: [] }));
  }

  return (
    <Panel>
      <div className="row between">
        <div>
          <h2>A player's reel</h2>
          <p className="soft" style={{ margin: "4px 0 0" }}>
            Choose a player and their moments are cut, joined and given the song, in one go. Say how you want it cut, or leave it plain.
          </p>
        </div>
        {project.merged ? <Link className="btn sm secondary" to={`/app/match/${project.id}/reel`}>Open the reel</Link> : null}
      </div>
      <div className="plan" style={{ marginTop: 16 }}>
        <label className="field">
          <span>Player</span>
          <select value={name} disabled={busy || asking} onChange={(event) => { setName(event.target.value); setHeard(null); }}>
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
                <button key={row.id} type="button" className={role === row.id ? "on" : ""} aria-pressed={role === row.id} disabled={busy || asking || !has(row.id)} onClick={() => { setRole(row.id); setHeard(null); }}>
                  {row.label}
                </button>
              ))}
            </div>
          </div>
        ) : null}
        {person ? <ReelPlanFields plan={plan} disabled={busy || asking} onChange={(next) => { setPlan(next); setHeard(null); }} /> : null}
        {person ? (
          <div className="plan-row">
            <span>Edit</span>
            <div className="chips" role="group" aria-label="Edit">
              {EDITS.map((row) => (
                <button key={row.id} type="button" className={cut.edit === row.id ? "on" : ""} aria-pressed={cut.edit === row.id} disabled={busy || asking} title={row.says} onClick={() => { setCut({ ...cut, edit: row.id }); setHeard(null); }}>
                  {row.label}
                </button>
              ))}
            </div>
            <small className="soft">{EDITS.find((row) => row.id === cut.edit)?.says}</small>
          </div>
        ) : null}
        {person ? (
          <div className="plan-row">
            <span>On each clip</span>
            <div className="chips" role="group" aria-label="On each clip">
              {WORDS.map((row) => (
                <button key={row.id} type="button" className={cut.captions === row.id ? "on" : ""} aria-pressed={cut.captions === row.id} disabled={busy || asking} onClick={() => { setCut({ ...cut, captions: row.id }); setHeard(null); }}>
                  {cut.edit === "crazy" && row.id === "tag" ? "Lines and SIX! / WICKET!" : row.label}
                </button>
              ))}
            </div>
          </div>
        ) : null}
        <label className="field">
          <span>How to cut it, in your words</span>
          <textarea
            value={words}
            rows={2}
            maxLength={600}
            disabled={busy || asking}
            placeholder="Only his wickets, the best first, cut tight, no music. Or: make it a crazy edit. Or: fix the clips, the run-up is too long"
            onChange={(event) => setWords(event.target.value)}
          />
        </label>
        <div className="row">
          <button type="button" className="btn sm secondary" disabled={busy || asking || !words.trim()} onClick={ask}>
            {asking ? (<><Spinner />Reading</>) : "Set it up this way"}
          </button>
          <span className="soft">Reads your words back without cutting anything. Make the reel reads them too.</span>
        </div>
        {heard?.said ? <p className="soft" style={{ margin: 0 }}>{heard.said}</p> : null}
        {heard?.trouble ? <p className="soft bad" style={{ margin: 0 }}>{heard.trouble}</p> : null}
        {heard?.cannot.map((note) => (
          <p key={note} className="soft bad" style={{ margin: 0 }}>Not done: {note}</p>
        ))}
        {extras.length ? (
          <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
            {extras.map((text) => (
              <span key={text} className="badge-pill plain">{text}</span>
            ))}
            <button type="button" className="btn sm secondary" disabled={busy || asking} onClick={() => { setCut({ ...PLAIN, captions: cut.captions, edit: cut.edit }); setHeard(null); }}>
              Cut it plain
            </button>
          </div>
        ) : null}
      </div>
      {person ? (
        <div className="row" style={{ marginTop: 16 }}>
          <button
            type="button"
            className="btn"
            disabled={busy || asking || !theirs.length}
            onClick={make}
          >
            {asking ? (<><Spinner />Reading</>) : starting ? (<><Spinner />Starting</>) : "Make the reel"}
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
