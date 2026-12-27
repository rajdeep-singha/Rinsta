# cricreel

Highlight desk for Instagram clips. Load a match or a podcast, mark the moment, download a vertical cut and the caption.

The files it downloads go in `workspaces/` and stay out of git.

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

The desk shows how much of the card was found. A clip marked "time approximate" is one the bar skipped past.

**How long a clip is.** A four or a six is five seconds: two before the bat meets the ball and three after. The pitch movement puts the ball within a second or two, and the crack of the bat, when it can be heard, is the ball itself. A boundary that was not heard is still five seconds but starts a second earlier; one that was neither seen nor heard is seven. A wicket is eight. A clip stops before the stream's full-screen OUT / 4 / 6 card, so the card is never in a reel. Only a moment the bar skipped past is long, because its ball could not be placed; trim it on the reel page. The lengths are constants at the top of `highlights/events.py`.

**What is on the video.** Nothing is written on a clip unless someone types a caption for it. A built reel has no watermark over the cricket; its name comes at the end, on the end card.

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
2. **Modal.** Make a secret named `cricreel` holding `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` and `YT_COOKIES_B64` (a Netscape YouTube cookies file, base64 encoded). Then `modal deploy modal_app.py`.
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

**A player's reel.** Once a match's moments are found, the match page has "A player's reel": choose a player, then their batting (the sixes and fours they hit), their bowling (the wickets they took) or both, how long the reel may be, and a song. Their moments are cut, joined in match order and given the song in one go, on the server, so the page can be closed; the reel opens when it is ready and can be edited like any other. It replaces the match's reel. A moment whose time is only approximate is left out unless it is all the player has. Any other reel is ticked by hand, as before.

**Where a clip is cut from the picture.** A reel is a tall strip, about a third of the wide picture. It is not always taken from the middle: a camera on a stand is nudged between overs, and the pitch ends up to one side. Each moment is looked at for where things move round the ball (`cricreel/highlights/framing.py`), and a clip is cut where the nine moments nearest it in time agree the cricket is, so one fielder walking off does not pull it away. What was found is kept in `framing.json` beside the match. A clip cut before this is cut again the next time its reel is rebuilt.

**The end card.** A built reel ends on two and a half seconds of card: "MADE WITH" over the Rinsta logo (`assets/rinsta-logo.png`) on a dark ground, and a voice saying "Made with Rinsta". The voice is a recording, `assets/made-with-rinsta.m4a`; put another file there to change it, and with no file the card is silent. A song under the reel fades out before the card, and the voice is heard at its own level whatever the match sound is set to. The reel's length on the page is still the cricket alone. The word is `CRICREEL_END_CARD`, RINSTA unless set, and `off` for no card; any other word is written out in place of the logo.

**Editing a built reel.** Under "Your reel" each moment can be moved, taken out, started or ended earlier or later in half-second steps, or given a caption, and other moments added. Nothing is cut until "Rebuild the reel".

**Music.** Songs belong to the site, not to one match. Add one with "Add a song" on a match page, or drop an mp3, m4a, aac, wav, ogg or flac file in `songs/` in the repo; it is taken in the next time a match page opens. Each song is listened to once (`cricreel/music.py`) for its hooks: the places it steps up in loudness and stays up, the drop or the first bar of a chorus. Picking a song puts its strongest hook on the first shot of the reel. From there choose another hook or shot, drag the song under the reel, or nudge it by a tenth of a second; the page plays the reel and the song together, so nothing is rendered until "Put the music in the reel". A reel rebuilt after an edit keeps the hook on the shot it was put on. The shot is known for clips that came from moments; for a clip cut by hand, pause on the shot and choose the playhead. In the bucket, songs live in `songs/`, beside `workspaces/`, so the clear-out of old matches leaves them alone.

**Public pages.** A match with a built reel has a "Make public" button. It copies the reel and its clips to `public/<random id>/` in the bucket and gives a link, `/watch/<random id>`, that anyone can open without signing in. Only the reel and clips are reachable from it. The copy outlives the match's own 24 hours and is removed with "Make private" on the match, or "Take down" under Matches. The bucket's lifecycle rule must be limited to the `workspaces/` prefix, or it deletes public pages too.

The switches are `STORE` (local or r2), `RUNNER` (local or modal) and `CRICREEL_READER` (vision on a Mac, rapid anywhere). Left alone, everything runs on one machine as before.

## Web layout

`/` is the landing page: a WebGL strip of sample reels behind a glass rim. `/app` is the working app, in the same shape and colours as the clipping app: New match, Matches, a match page where you tick moments and build the reel, and the clip desk for hand edits.

```
web/src/api            calls to the backend, one file per area
web/src/hooks          useMatch (a match and its reel), useDesk (the clip desk), useSession, useTheme
web/src/components     ui/ (panel, field, badge), layout/Shell, lab/ (landing chrome), the desks
web/src/lib/gallery    the landing strip: engine and shaders
web/src/pages          Landing, NewMatch, Matches, MatchPage, Desk
web/src/styles         index.css (tokens and desk), app.css (app pages), lab.css (landing)
```
