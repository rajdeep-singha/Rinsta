# cricreel

cricreel turns a full recording of a local cricket match into short vertical reels for Instagram. On the site it is called Rinsta.

Give it the YouTube link of a match that was streamed with a CricHeroes score bar. It finds every four, six and wicket, cuts a clip round each ball, and builds a reel for one player: their batting, their bowling or their fielding. Nobody has to watch the match to do it.

## What it does

1. **Takes a match.** A YouTube link, or an uploaded video. The scorecard comes from CricHeroes.
2. **Finds the moments.** It reads the score bar through the whole match, so it knows when each four, six and wicket was scored and who was batting and bowling.
3. **Puts each clip on the ball.** The score bar changes some time after the ball. The bat's sound, and then a model looking at frames of the pitch, find the ball itself, and the clip starts on the bowler's run-up.
4. **Builds a player's reel.** Choose a player and a side of their game. Their clips are cut tall, marked 4, 6 or OUT, joined, given a song and an end card. Or choose the crazy edit: an opening card, short clips, a flash and SIX! on each ball, the best of them again at the end.
5. **Takes direction in words.** "Only his wickets, the best first, no music", or "fix the clips, the run-up is too long". An editor model turns the words into a plan and the reel is cut to it.
6. **Shares it.** Download the reel, or make a public page for it.

There is also a desk for cutting a clip by hand from a match or a podcast: mark the moment, download a vertical cut and the caption.

## Architecture

Four pieces. The web app is the only thing a person touches, the API keeps no files of its own, the worker does everything slow, and the bucket holds every file and all the state.

```mermaid
flowchart LR
    person(["Person in a browser"])
    web["Web app<br/>React + Vite, on Vercel"]
    api["API<br/>FastAPI, on Render"]
    worker["Worker<br/>Modal: ffmpeg, OCR, sound, picture check"]
    bucket[("Cloudflare R2<br/>videos, clips, reels, songs, match state")]
    google["Google sign-in<br/>or an access code"]
    youtube["YouTube<br/>the match video"]
    cricheroes["CricHeroes<br/>the scorecard"]
    model["Editor model<br/>through a Cursor or Anthropic key"]

    person --> web
    web -. "who is this" .-> google
    web -- "requests, with a token" --> api
    web -- "plays video and reels from signed links" --> bucket
    api -- "starts jobs, reads progress" --> worker
    api <-- "match state as JSON" --> bucket
    worker <-- "video in, clips and reels out" --> bucket
    worker -- "downloads" --> youtube
    worker -- "reads" --> cricheroes
    api -- "reads, when a scorecard link is pasted" --> cricheroes
    worker -- "frames of each ball, and the words someone typed" --> model
```

| Piece | Where it runs | What it is for | Code |
|---|---|---|---|
| Web app | Vercel | The pages: new match, matches, a match and its reel, public reel pages | `web/` |
| API | Render | Sign-in, who may see which match, starting jobs, handing out links | `api/` |
| Worker | Modal | Downloading, scanning, finding moments, checking clips, cutting and joining | `modal_app.py`, `cricreel/`, `api/media.py` |
| Storage | Cloudflare R2 | Every file and each match's state. Matches older than `RETAIN_HOURS` are deleted | `api/files.py` |
| Editor model | Cursor or Anthropic | Looks at each ball, finds the stumps for the cut, and turns typed words into a cut plan | `cricreel/editor.py` |

On one machine the same code runs with no cloud at all: `STORE=local` keeps files in `workspaces/` (which stays out of git), `RUNNER=local` runs the jobs in the API's own process, and with no sign-in set up there is none.

## From a match to a reel

```mermaid
flowchart TD
    link["Match link or upload"] --> download["Download the video"]
    download --> scan["Read the score bar on every second<br/>scan.py"]
    scan --> timeline["Score states, innings by innings<br/>timeline.py"]
    card["CricHeroes scorecard"] --> events
    timeline --> events["Each four, six and wicket, checked against the card<br/>events.py, score.py"]
    events --> sound["Move each moment onto the sound of the bat<br/>sound.py"]
    sound --> check["Show each ball to the model, cut the clip round it<br/>check.py"]
    check --> moments[("The match's moments")]

    moments --> pick["Choose a player and a side of their game<br/>pick.py"]
    words["How to cut it, in words"] --> plan["The editor makes a plan<br/>editor.py, plan.py"]
    plan --> pick
    plan -. "fix the clips" .-> again["Look at those clips again, closely<br/>check.py"]
    again --> pick
    pick --> cut["Cut each clip tall, where the cricket is<br/>framing.py"]
    cut --> mark["4, 6 or OUT on each clip"]
    mark --> join["Join, add the song and the end card"]
    join --> reel(["The reel: download it or make it public"])
```

The first half runs once a match, when someone presses "Find the moments". The second half runs each time a reel is made, and takes a minute or two.

## Where things are

```
api/                   the web API: routes (main.py), match state and jobs (store.py), sign-in (auth.py), files (files.py),
                       and cutting, marking and joining clips with ffmpeg (media.py)
cricreel/              the engine, usable from the command line with no API
cricreel/highlights/   finding and timing the moments: scan, timeline, events, score, sound, check, pick, plan, framing
cricreel/scorecard/    reading a CricHeroes scorecard
cricreel/overlay/      reading the score bar off a frame: the score, the overs, the batters and the bowler
cricreel/editor.py     the one place a model is asked anything
api/crazy.py           the crazy edit: its cards, lines, bursts and words
modal_app.py           the worker, as Modal sees it
web/                   the site
tests/                 uv run pytest
```

## Settings

```bash
cp .env.example .env
cp web/.env.example web/.env
```

Every setting has a default, so both files can stay as they are on a Mac. On a server, set the same names as real environment variables.

## Desk

```bash
uv sync
cd web && npm install && cd ..
uv run uvicorn api.main:app --reload --port 8000
cd web && npm run dev
```

Open http://127.0.0.1:5173

## How highlights are found

1. `highlights/scan.py` reads the score bar on every second of the match.
2. `highlights/timeline.py` turns the readings into score states, innings by innings.
3. `highlights/events.py` takes each wicket from the CricHeroes fall of wickets and each four and six from a batter's own figures, then checks the counts against the card.
4. `highlights/score.py` ranks them S, A and B.
5. `highlights/sound.py` listens for the bat and moves each moment onto it.
6. `highlights/check.py` shows each ball to the editor's model and cuts the clip round the frame it reaches the batter in.

The desk shows how much of the card was found. A clip marked "time approximate" is one the bar skipped past.

**How long a clip is.** Every clip starts four seconds before the ball reaches the batter: the bowler's run-up, and not the wait before it. A four or a six runs four seconds after the bat, a wicket six, and a catch two more, for the ball to come down. That holds once the ball has been found in the picture (below). Until then a time may be a second or more out, and the clip keeps slack for it: a boundary that was not heard starts a second earlier, one neither seen nor heard is ten seconds, a wicket starts five seconds before its shout and a stumping or run out eight. A clip stops before the stream's full-screen OUT / 4 / 6 card, so the card is never in a reel. Only a moment the bar skipped past is long, because its ball could not be placed; trim it on the reel page. The lengths are constants at the top of `highlights/events.py`: `LEAD` is the run-up.

**When a four or a six was hit.** One ball is bowled between two changes of the bar, so `highlights/sound.py` listens to that whole wait, however long the scorer took, and the sharpest sound in it is the bat. Listening only round where the pitch moved, as it did before, lost every ball a slow scorer entered late: on the test match 11 of 42 clips had no shot in them, and now one has.

**Each ball is looked at.** Sound cannot place every ball: a bat far from the microphone, a wicket whose shout came late. So when the moments are found, `highlights/check.py` shows each one to the editor's model as a sheet of numbered frames a quarter of a second apart and asks which frame the ball reaches the batter in. The clip is cut round that frame. A ball near the edge of the sheet is looked at again in the middle; with no ball on the sheet, the wait back to the bar's last change is searched. The frames are cut to the band of the picture the cricket is played in, measured from where things move round the balls, so a camera set low shows the players as large as one set high. With no ball where the sound put it, the wait between the bar's two changes is searched a sheet at a time, and the seconds before the earlier change last, because the ball before is in them. A moment whose ball still cannot be found is marked unseen and keeps the clip the sound gave it. It stays in a reel: the check can be wrong, and a wicket missing from a bowler's reel is worse than a clip that needs a trim. A moment not looked at then, because the editor was not set up or was busy, is looked at when a reel is first made of it. It needs the editor's key (`CURSOR_API_KEY` or `ANTHROPIC_API_KEY`); without one the clips keep the times the sound gave. On the test match, 3 hours 50 minutes with 54 timed moments, it took three minutes, and the ball was inside the clip with the run-up right for 54 of 54, against 33 before either change.

**When a wicket fell.** The scorer can take a minute or two to enter a wicket, the celebrating moves the pitch more than the ball did, and one click in a minute of sound is as likely a bat being tapped as the ball. What marks a wicket is the fielders: they shout, all at once, and keep shouting. So `highlights/sound.py` puts a wicket a second before the first place the sound steps up and stays up, between the bar's last update and the wicket's card. The step it looks for was set on one match's twelve wickets, where it put the ball inside the clip for eleven. A catch in the deep with nobody near the microphone is the kind it misses.

**What is on the video.** A clip ticked by hand has nothing written on it unless someone types a caption for it. A player's reel made in one go has one word a clip, in a badge at the top: 4, 6 or OUT, coming on as the ball is played. Nobody's name is written on a clip: who was out and how is not something a reel can be asked to say. A built reel has no watermark over the cricket; its name comes at the end, on the end card.

## Engine

```bash
uv run cricreel scorecard "https://www.youtube.com/watch?v=leXem9Cfuhc"
uv run cricreel highlights "https://www.youtube.com/watch?v=leXem9Cfuhc"
uv run cricreel bar frame.jpg
uv run cricreel lag "https://www.youtube.com/watch?v=leXem9Cfuhc" --start 1:39:30 --end 1:41:00
uv run pytest
```

`scorecard` writes `workspaces/<id>/match.json`.
`highlights` scans the match and prints every out, six and four with the scorecard check.
`bar` prints the score, the overs, both batters and the bowler from a frame.
`lag` downloads that stretch of the match and reports when the score bar changes.

## Deploying

Three pieces, the same shape as the clipping app: the API on Render, the slow work on Modal, files in a Cloudflare R2 bucket, the web on Vercel. Nothing is kept on the API machine.

1. **R2.** Make a bucket for cricreel and an access key that can read and write it. Add a lifecycle rule that deletes objects after 2 days, as a backstop to the app's own 1-day cleanup.
2. **Modal.** Make a secret named `cricreel` holding `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` and `YT_COOKIES_B64` (a Netscape YouTube cookies file, base64 encoded), and `CURSOR_API_KEY` or `ANTHROPIC_API_KEY` for the editor. Then `modal deploy modal_app.py`.
3. **Google.** Make an OAuth client id of type Web application. Put the Vercel address under Authorised JavaScript origins.
4. **Render.** New Blueprint from this repo; it reads `render.yaml`. Fill in `CORS_ORIGINS` (the Vercel address), `GOOGLE_CLIENT_ID`, `ALLOWED_EMAILS` (optional, comma separated), the four R2 values, and `MODAL_TOKEN_ID` / `MODAL_TOKEN_SECRET`.
5. **Vercel.** Import the repo with root directory `web`, and set `VITE_API_URL` to the Render address.
6. **Check.** Sign in, paste a match link, and see the scorecard counts fill in on the match page.

### Who can sign in

Run these from this machine. `STORE=r2` makes them change the live site; without it they only change the local list.

```bash
# Give a normal user access
STORE=r2 uv run python manage.py adduser "Their Name" --email someone@gmail.com

# Give an admin access
STORE=r2 uv run python manage.py adduser "Their Name" --email someone@gmail.com --admin

# See who has access
STORE=r2 uv run python manage.py users

# Take access away
STORE=r2 uv run python manage.py removeuser someone@gmail.com
```

- An admin sees every match and who opened it. Everyone else sees only the matches they opened. This holds for the address as well as the list: a match someone else opened answers as not found, for its page, its video, its clips and its reel. Pasting the same YouTube link is opening it too, so two people who paste one link share that match.
- The site picks a change up within half a minute.
- The list is `config/users.json` in the bucket. The bucket's lifecycle rule must be limited to the `workspaces/` prefix, or it deletes the list.
- `ALLOWED_EMAILS` on Render is an optional second list that works even if that file is missing.
- `ACCESS_CODES` on Render is the other way in: one or more codes, comma separated. The sign-in page then shows an access code box, and whoever types a code comes in as that code's guest. Everyone with the same code is the same guest, so they share their matches; a guest is never an admin. Take the code out and its guests are out. After twenty wrong codes in five minutes, no code is taken until the five minutes have passed.
- How long matches are kept is `RETAIN_HOURS`.

**A player's reel.** Once a match's moments are found, the match page has "A player's reel": choose a player, then their batting (the sixes and fours they hit), their bowling (the wickets they took), their fielding (the catches, stumpings and run outs that were theirs) or all of it, how long the reel may be, and a song. Their moments are cut, joined and given the song in one go, on the server, so the page can be closed; the reel opens when it is ready and can be edited like any other. It replaces the match's reel. A moment whose time is only approximate is left out unless it is all the player has. Any other reel is ticked by hand, as before.

**Saying how to cut it.** Under the choices is a box: "only his wickets, the best first, cut tight, no music". "Set it up this way" sends the words to the editor (`cricreel/editor.py`), which answers with a plan: the same choices the page has, and a few it does not. The page shows the plan read back in plain words and anything asked that a reel cannot do, and nothing is cut until "Make the reel". What a plan can say is all in `cricreel/highlights/plan.py`:

- which moments: kinds (wickets, sixes, fours), how the wicket fell (caught, bowled, lbw, stumped, run out, caught and bowled), and moments left out by name
- the order: as played, the best first, or building to the best
- a catch in the outfield cuts, once the ball is in the air, to the whole wide picture over a blurred copy of itself, so a fielder anywhere in the picture is in the reel. The camera is on a stand and does not follow the ball, so a catch taken outside the picture cannot be shown; the whole picture is never wrong about where the fielder is, which a guess at it was
- what is written on each clip: 4, 6 or OUT in a badge (the usual), or nothing. This one is also a choice on the page. The scorecard's line, with its names, is no longer one of the choices; a plan kept from when it was is read as 4, 6 or OUT
- the edit: plain, or crazy ("The crazy edit", below). Also a choice on the page
- a fade, clips cut tight round the ball, and the song with the match sound, alone, or not at all
- clips that are not right: "fix the clips", "the run-up is too long", "the catch clip is wrong". Each clip named, or every one, is looked at again closely when the reel is made (`check.close`): the model is asked for the frame the bowler is first seen running in as well as the frame the ball reaches the batter, and the clip starts three quarters of a second before that run-up, never more than the usual four seconds before the ball and never less than two. The moment keeps that cut for every reel after
- one end of one clip moved, when someone says which and which way: "start the stumping two seconds later", "let the catch run longer". Up to five seconds, and a second is always kept each side of the ball

The model only chooses among these. A value that is not one of the plan's choices is dropped, a moment's id is kept only if the match has it, a player only if the scorecard named them; making a plan, it never picks a time or writes on the video. The same model also looks at each ball ("Each ball is looked at", above), and there too it only names a frame. The editor is the Cursor agent when `CURSOR_API_KEY` is set and Claude when `ANTHROPIC_API_KEY` is. Through the Cursor key it asks the model named in `EDITOR_MODEL` to make a plan and the one named in `CHECK_MODEL` to look at each ball, both `claude-opus-5-6` unless set. On the test match grok-4.7 made plans as well (10 of 10) but placed the ball right for 42 of 54 moments against 54 of 54, and took eight times as long; with neither the box says the editor is not set up, and everything else works. The call is made where the slow work runs, so on the cloud the key goes in the Modal secret. Locally the libraries are an extra: `uv sync --extra editor`.

**Trying it out without a key.** On a desk with Claude Code installed and signed in, `CRICREEL_EDITOR=claude-code` in `.env` has the editor ask that instead, whatever keys are set: each question starts `claude -p` once, with no tools and none of the desk's own settings, and a ball's frames go to it as a picture. It needs no library and spends nothing on a key. `CLAUDE_CODE_MODEL` names the model, and empty is the one Claude Code uses there. Leave both out on a server: the worker has no Claude Code, and uses the keys. On the test match it saw the ball in 54 of 54 timed moments, the scan and the looking together taking a little over eight minutes.

**Where a clip is cut from the picture.** A reel is a tall strip, about a third of the wide picture. It is not always taken from the middle: a camera on a stand is turned between overs, and the pitch ends up to one side. So the editor's model is shown one frame of each moment, at its ball, with twenty numbered columns ruled on it, and says which column the stumps at each end stand in and where the batter on strike is (`cricreel/highlights/framing.py`). The clip is cut with the stumps in the middle, leaning a third of the way to the batter. A moment whose stumps are not where the moments before and after it have theirs is looked at a second time, a second and a half earlier: agreeing with itself it stands, otherwise it takes its neighbours' place. It is done when the moments are found, after each ball has been found, and for a moment not looked at then, when a reel is first made of it; a clip cut before its stumps were seen is cut again the next time its reel is built.

With no editor to ask, each moment is looked at for where things move round the ball, and a clip is cut where the nine moments nearest it in time agree the cricket is; what was found is kept in `framing.json` beside the match. That was the only way before, and it is a guess: on the test match the camera was turned for two overs, the nine moments nearest were mostly from before the turn, and a reel had its batter at the edge of the picture for fourteen seconds. Over the 54 timed moments of that match the batter and the stumps were in the middle half of the reel for 44 by movement and for 54 by sight, judged by eye on a frame of each with both cuts drawn on it.

**The crazy edit.** "Edit" on the page is Plain or Crazy, and saying "make it a crazy edit" in the box sets the same thing. A crazy reel is cut loud, for someone scrolling (`api/crazy.py` draws it, `cricreel/highlights/plan.py` says what goes on which clip):

- it opens on a frozen frame of the reel's first six, the batter lit and the rest sunk into night under a sunburst, with a huge 6 over STOP SCROLLING, then the player's first name over THE SHOW BEGINS. A reel with no sixes opens on a 4, one with only wickets on OUT
- each clip is short: 1.8 seconds before the ball and 2.4 after, a wicket 2.2 and 3.2. A line runs across the top, taken in turn (WATCH THIS..., AGAIN?!, ARE YOU SERIOUS?), and the first wicket after some batting says NOW WITH THE BALL...
- as the bat meets the ball the picture flashes white, punches in and shakes, a ring and sparks open from where the batter stands, and a word lands: SIX!, BOOM!, FOUR!, WICKET!, CAUGHT! for a catch that was theirs. Where the batter stands is what the model saw; with no model it is the middle of the picture
- after the last clip the best four balls come round again, under a second each and closer in, under REPLAY THE CARNAGE, and a card asks RATE THIS, 1 TO 10?, TAG YOUR BOWLER. Then the end card, as on any reel
- with "Nothing" chosen for what is written, the flash and the burst stay and the words go. A catch does not cut to the whole picture, and there is no fade

The words are in one font, Anton, kept in `assets/fonts` under its open licence, so they look the same on a Mac and on the worker. The ball's time and where the clip is cut are found as for any reel; the crazy edit only changes what is laid over them. A crazy reel stays crazy when it is changed by hand and rebuilt, and making the reel plain again takes it all off. The player's first name is on the opening card and nowhere else.

**On a phone.** Every page is laid out for a phone as well as a desk: nothing is wider than the screen, whatever is pressed is at least forty high, and a box that is typed in does not make the phone zoom. Under 640 wide the lists go to one column: a moment's badges and its Preview and Edit sit on a line under it, a reel's clip has its Up, Down, Style and Remove as four buttons under it, a long run of choices in the music is swiped sideways, and the button that carries a page on is as wide as the page. The public page shows the reel first and its clips two across. The rules are at the end of each file in `web/src/styles`, under "on a phone". On the landing page a phone gets the same parts one under another, and only the cards in sight play.

**The end card.** A built reel ends on two and a half seconds of card: "MADE WITH" over the Rinsta logo (`assets/rinsta-logo.png`) on a dark ground. The card has no sound: a song under the reel fades out before it. The reel's length on the page is still the cricket alone. The word is `CRICREEL_END_CARD`, RINSTA unless set, and `off` for no card; any other word is written out in place of the logo.

**Editing a built reel.** Under "Your reel" each moment can be moved, taken out, started or ended earlier or later in half-second steps, or given a caption, and other moments added. Nothing is cut until "Rebuild the reel".

**Music.** Songs belong to the site, not to one match. Add one with "Add a song" on a match page, or drop an mp3, m4a, aac, wav, ogg or flac file in `songs/` in the repo; it is taken in the next time a match page opens. Each song is listened to once (`cricreel/music.py`) for its hooks: the places it steps up in loudness and stays up, the drop or the first bar of a chorus. Picking a song puts its strongest hook on the first shot of the reel. From there choose another hook or shot, drag the song under the reel, or nudge it by a tenth of a second; the page plays the reel and the song together, so nothing is rendered until "Put the music in the reel". A reel rebuilt after an edit keeps the hook on the shot it was put on. The shot is known for clips that came from moments; for a clip cut by hand, pause on the shot and choose the playhead. In the bucket, songs live in `songs/`, beside `workspaces/`, so the clear-out of old matches leaves them alone.

**Public pages.** A match with a built reel has a "Make public" button. It copies the reel and its clips to `public/<random id>/` in the bucket and gives a link, `/watch/<random id>`, that anyone can open without signing in. Only the reel and clips are reachable from it. The copy outlives the match's own 24 hours and is removed with "Make private" on the match, or "Take down" under Matches. The bucket's lifecycle rule must be limited to the `workspaces/` prefix, or it deletes public pages too.

The switches are `STORE` (local or r2), `RUNNER` (local or modal) and `CRICREEL_READER` (vision on a Mac, rapid anywhere). Left alone, everything runs on one machine as before.

## Web layout

`/` is the landing page, laid out as the clipping app's is: one drawn frame that fits the window, with the name of the thing, two lines saying what it does, a strip of tall cards on a curve that drifts past and can be dragged, each playing a shot, and a way in; under it, panels saying how it works. The shots are ten clips from a real match in `web/public/reel` (`shot-01.mp4` to `shot-10.mp4`, each with a `.jpg` shown until it loads), cut as a reel's clips are but closer: 480 by 790, four seconds round the ball, close on the batter, with the 4, 6 or OUT a reel puts on them and without the score bar, so nobody's name is on the page. `uv run python tools/landing_shots.py <match id> <moment id> ...` cuts them again from any match on this machine whose moments are found, in the order the moments are given; the ten there now are from the Mount Ville match. `/app` is the working app, in the same shape and colours as the clipping app: New match, Matches, a match page where you tick moments and build the reel, and the clip desk for hand edits.

```
web/src/api            calls to the backend, one file per area
web/src/hooks          useMatch (a match and its reel), useDesk (the clip desk), useSession, useTheme
web/src/components     ui/ (panel, field, badge), layout/Shell, landing/strip (the landing page's cards), the desks
web/src/pages          Landing, NewMatch, Matches, MatchPage, Desk
web/src/styles         index.css (tokens and desk), app.css (app pages), landing.css (landing)
```
