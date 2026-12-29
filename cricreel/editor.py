"""The editor: a sentence about how a reel should be cut, turned into a plan.

Someone types "only his wickets, best first, cut them tight, no music".
A model reads that beside the moments found and the plan as the page has it,
and answers with the fields to change. Nothing it says is trusted: each value
is kept only if it is one of the plan's own choices, a moment's id only if the
match has it, a player only if the scorecard named them. The builder then cuts
the reel from the plan, as it does one made by ticking the page, so a model
never picks a time, writes a caption or touches the video.

The same model checks the clips before anyone watches them. see() shows it a
sheet of a moment's frames and cricreel.highlights.check asks which one the
ball reaches the batter in. There too it only answers a question: the clip is
cut round the frame it names by the rule every clip is cut by.

The model is the Cursor agent when CURSOR_API_KEY is set, Claude when
ANTHROPIC_API_KEY is. With neither, there is no editor and the page says so.
On a desk that has Claude Code signed in, CRICREEL_EDITOR=claude-code asks that
instead of either key, so trying things out costs nothing on a paid key.
"""
import base64
import json
import re
import shutil
import subprocess
import tempfile

from cricreel import config, run
from cricreel.highlights import plan as plans

WORDS = 600       # the longest request read
NOTES = 4         # the most things it may say it cannot do
NOTE = 160        # and how long each may be


class NoEditor(ValueError):
    """The editor cannot be asked: no key, the model's library is missing, or the call failed."""


CODE = "claude-code"   # CRICREEL_EDITOR: ask the Claude Code signed in on this machine, whatever keys are set
CODE_SECONDS = 300     # one answer is given up on after this long


def _code():
    """Where Claude Code is on this machine, when it is the editor asked for and it is installed."""
    return shutil.which("claude", path=run.tool_env().get("PATH")) if config.EDITOR == CODE else None


def ready():
    """Whether there is a model to ask."""
    if config.EDITOR == CODE:
        return bool(_code())
    return bool(config.CURSOR_API_KEY or config.ANTHROPIC_API_KEY)


def ask(prompt, picture=None):
    """One text answer from the model. picture is a JPEG, as bytes, for it to look at."""
    if config.EDITOR == CODE:
        return _ask_code(prompt, picture)
    if config.CURSOR_API_KEY:
        return _ask_cursor(prompt, picture)
    if config.ANTHROPIC_API_KEY:
        return _ask_claude(prompt, picture)
    raise NoEditor("The editor is not set up. Set CURSOR_API_KEY or ANTHROPIC_API_KEY where the work runs.")


def see(prompt, picture):
    """What the model says about a picture: cricreel.highlights.check shows it a moment's frames."""
    return ask(prompt, picture)


def _ask_code(prompt, picture=None):
    """Ask the Claude Code on this machine, once, with no tools and none of the desk's own settings."""
    program = _code()
    if not program:
        raise NoEditor("Claude Code is not installed here. Install it, or take CRICREEL_EDITOR out of .env.")
    content = [{"type": "text", "text": prompt}]
    if picture is not None:
        content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                       "data": base64.b64encode(picture).decode("ascii")}})
    cmd = [program, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--tools", "", "--safe-mode", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
           "--system-prompt", "You answer one question, exactly in the form it asks for. You have no tools."]
    if config.CODE_MODEL:
        cmd += ["--model", config.CODE_MODEL]
    cwd = tempfile.mkdtemp(prefix="cricreel-editor-")  # an empty folder: it has no files to read
    try:
        proc = subprocess.run(cmd, input=json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n",
                              capture_output=True, text=True, cwd=cwd, timeout=CODE_SECONDS, env=run.tool_env())
    except subprocess.TimeoutExpired:
        raise NoEditor("The editor took too long. Try again.")
    except OSError:
        raise NoEditor("Claude Code could not be started here.")
    finally:
        shutil.rmtree(cwd, ignore_errors=True)
    text = ""
    for line in proc.stdout.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("type") == "result" and not row.get("is_error"):
            text = str(row.get("result") or "")
    if not text.strip():
        raise NoEditor("The editor gave no answer. Is Claude Code signed in on this machine?")
    return text


def _ask_cursor(prompt, picture=None):
    try:
        from cursor_sdk import Agent, AgentOptions, CursorSDKError, LocalAgentOptions, SDKImage, UserMessage
    except ImportError:
        raise NoEditor("The editor is not installed here: pip install cursor-sdk.")
    cwd = tempfile.mkdtemp(prefix="cricreel-editor-")  # an empty folder: the agent has no files to read
    message = prompt if picture is None else UserMessage(text=prompt, images=[SDKImage.from_data(picture, "image/jpeg")])
    try:
        # Shown a picture it is asked one question about it, so it gets no tools to go looking with.
        result = Agent.prompt(message, AgentOptions(
            api_key=config.CURSOR_API_KEY, model=config.EDITOR_MODEL if picture is None else config.CHECK_MODEL,
            local=LocalAgentOptions(cwd=cwd),
            tools=None if picture is None else []))
    except CursorSDKError as exc:
        raise NoEditor(f"The editor could not be reached ({str(exc)[:120]}).")
    finally:
        shutil.rmtree(cwd, ignore_errors=True)
    text = (result.result or "") if result.status == "finished" else ""
    if not text.strip():
        raise NoEditor("The editor gave no answer. Try again.")
    return text


def _ask_claude(prompt, picture=None):
    try:
        import anthropic
    except ImportError:
        raise NoEditor("The editor is not installed here: pip install anthropic.")
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    content = prompt
    if picture is not None:
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": base64.b64encode(picture).decode("ascii")}},
                   {"type": "text", "text": prompt}]
    try:
        # If the model declines, the same request is run on the one Anthropic names for that.
        response = client.beta.messages.create(
            model=config.CLAUDE_MODEL, max_tokens=8000, output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            messages=[{"role": "user", "content": content}],
        )
    except anthropic.AuthenticationError:
        raise NoEditor("The editor's key was refused. Check ANTHROPIC_API_KEY.")
    except anthropic.RateLimitError:
        raise NoEditor("The editor is busy. Try again in a minute.")
    except anthropic.APIStatusError as exc:
        raise NoEditor(f"The editor could not answer ({exc.status_code}).")
    except anthropic.APIConnectionError:
        raise NoEditor("The editor could not be reached.")
    if response.stop_reason != "end_turn":
        raise NoEditor("The editor gave no answer. Try again.")
    return "".join(block.text for block in response.content if block.type == "text")


def people(rows):
    """Everyone a reel can be made of: who hit, bowled or fielded a moment that was found."""
    names = {}
    for row in rows:
        for name in (row.get("player"), row.get("bowler"), row.get("fielder")):
            if name:
                names.setdefault(" ".join(str(name).casefold().split()), str(name))
    return names


def _moment(row):
    parts = [row.get("id"), row.get("kind"), row.get("over") or "-", row.get("player") or "-", row.get("bowler") or "-",
             row.get("how") or "-", row.get("fielder") or "-", row.get("tier") or "-"]
    return " | ".join(str(part) for part in parts)


def brief(words, plan, rows, songs=()):
    """What the model is asked: the plan's choices, the plan now, the moments, the songs, and the words."""
    lists = "\n".join(f'- "{name}": a list of any of {", ".join(choices)}. Empty keeps every one.'
                      for name, choices in plans.LISTS.items())
    return f"""You set the options for a short cricket highlight reel. Someone has said in their own words how they
want it cut. Answer with the options to change so the reel is cut that way. A program cuts the video from the options;
you only choose among them.

The options, each with the only values it may have:
- "player": whose reel it is. One of the names in the moments below, spelled as it is there.
- "role": batting (the sixes and fours they hit), bowling (the wickets they took), fielding (the catches, stumpings
  and run outs that were theirs), both (all of these).
{lists}
- "drop": a list of ids of moments to leave out, from the moments below.
- "rectify": a list of ids of moments whose clip is looked at again in the video and cut again, or ["all"] for every
  clip in the reel. Use it when they say a clip, or the clips, are wrong, off, badly timed, missing the ball or not
  perfect, that a run-up is too long, or ask to fix, rectify, correct, redo or recheck them. [] asks for none.
- "trim": an object: a moment's id to [seconds to move its start, seconds to move its end]. Positive is later,
  negative earlier, 0 leaves that end alone, and {round(plans.TRIM_MOST)} is the most. Use it only when they say which end of
  which clip to move and which way, such as "start the stumping two seconds later" or "let the catch run longer".
  With no number said, move it 1.5. A clip that is just wrong goes in "rectify", not here.
- "order": match (as they were played), best_first, best_last (building to the best).
- "catches": wide (after the ball, a catch in the outfield is shown in the whole picture, so the fielder is seen) or
  pitch (the picture stays on the pitch).
- "captions": tag (4, 6 or OUT comes up on each clip, and nothing else), none (nothing is written).
- "edit": plain, or crazy: cut loud, for someone scrolling. An opening card, short clips with a line across the top,
  a flash, a burst and a word such as SIX! as the bat meets the ball, the best balls again at the end, and a card
  asking for a rating. Use it when they ask for a crazy, hype, viral, flashy, loud or high-energy edit, or effects.
- "fade": true or false. Each clip fades in and out.
- "pace": normal, or tight (less before and after each ball).
- "sound": both (match sound and the song), music (the song only), match (no song).
- "seconds": the longest the reel may be, 0 to {round(plans.LONGEST)}. 0 is every moment.
- "song": the id of one of the songs below, or "" for none.

The options now:
{json.dumps(plans.clean(plan), sort_keys=True)}

The moments found, one a line: id | kind | over | batter | bowler | how out | fielder | tier (S is the best)
{chr(10).join(_moment(row) for row in rows) or "(none)"}

The songs: id | name
{chr(10).join(f"{song.get('id')} | {song.get('name')}" for song in songs) or "(none)"}

What they said:
<words>
{str(words)[:WORDS]}
</words>

Answer with one JSON object and nothing else:
{{"plan": {{only the options that change, with their new values}}, "cannot": ["one short plain sentence for each thing
they asked that these options cannot do"]}}
Leave an option out to keep it as it is. If they ask for something no option does, such as text of their own, a
player's name or the scorecard's line on the clips, a filter, a slow motion replay, or following a fielder who is out
of the picture, say so in "cannot" and change nothing for it. Put nothing
in "cannot" about what you did do."""


def _object(text):
    """The JSON object in a model's answer, which may come wrapped in a code fence or a sentence."""
    text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", str(text or "").strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise NoEditor("The editor's answer could not be read. Try saying it another way.")
    try:
        found = json.loads(text[start:end + 1])
    except ValueError:
        raise NoEditor("The editor's answer could not be read. Try saying it another way.")
    if not isinstance(found, dict):
        raise NoEditor("The editor's answer could not be read. Try saying it another way.")
    return found


def read(text, plan, rows, songs=()):
    """The plan after a model's answer, and what it said it cannot do. Only values the plan allows are taken."""
    answer = _object(text)
    changes = answer.get("plan") if isinstance(answer.get("plan"), dict) else {}
    out = plans.clean(plan)
    for name, (choices, _) in plans.CHOICES.items():
        if changes.get(name) in choices:
            out[name] = changes[name]
    for name, choices in plans.LISTS.items():
        if isinstance(changes.get(name), list):
            out[name] = [value for value in choices if value in changes[name]]
    known = {row.get("id") for row in rows}
    if isinstance(changes.get("drop"), list):
        out["drop"] = sorted({str(value) for value in changes["drop"]} & known)
    if isinstance(changes.get("rectify"), list):
        out["rectify"] = sorted({str(value) for value in changes["rectify"]} & (known | {plans.ALL}))
    if isinstance(changes.get("trim"), dict):
        out["trim"] = {}
        for name, by in changes["trim"].items():
            numbers = isinstance(by, list) and len(by) == 2 and all(
                isinstance(value, (int, float)) and not isinstance(value, bool) for value in by)
            if name in known and numbers:
                out["trim"][name] = by
    if isinstance(changes.get("fade"), bool):
        out["fade"] = changes["fade"]
    if isinstance(changes.get("seconds"), (int, float)) and not isinstance(changes["seconds"], bool):
        out["seconds"] = min(plans.LONGEST, max(0.0, float(changes["seconds"])))
    if isinstance(changes.get("song"), str) and changes["song"] in {song.get("id") for song in songs} | {""}:
        out["song"] = changes["song"]
    if isinstance(changes.get("player"), str):
        name = people(rows).get(" ".join(changes["player"].casefold().split()))
        if name:
            out["player"] = name
    notes = answer.get("cannot") if isinstance(answer.get("cannot"), list) else []
    cannot = [" ".join(str(note).split())[:NOTE] for note in notes if isinstance(note, str) and note.strip()][:NOTES]
    return plans.clean(out), cannot


def edit(words, plan, rows, songs=(), model=None):
    """The plan someone's words come to, and what was asked that a reel cannot do. model answers a prompt; ask, unless given."""
    if not str(words or "").strip():
        raise ValueError("Say how the reel should be cut.")
    return read((model or ask)(brief(words, plan, rows, songs)), plan, rows, songs)
