# Dad Mode social: Reels and Instagram auto-posting

Everything runs in GitHub Actions on this repository. Nothing needs a Mac.

```
social/reels/<id>.json      Reel scripts (shots, prompts, on-screen text, caption)
social/queue/<folder>/      Posts waiting to go out: post.json + media (served by GitHub Pages)
tools/social/make_reel.py   Script -> Runway clips -> finished 1080x1920 Reel in the queue
tools/social/post_buffer.py  Hands queued posts to Buffer, which publishes them on Instagram
```

## How a post goes out

1. **Make it.** Actions > **Make a Reel** > Run workflow, with a script such as
   `social/reels/dad-mode-activated.json`. It costs about $1.70 to $2.30 in Runway credits per Reel
   (talking shots use Veo 3.1 Fast at about $0.15 a second; silent shots use Gen-4 Turbo at $0.05).
   Tick "mock" for a free test with stand-in clips. The run opens a pull request with the Reel.
2. **Approve it.** Watch `reel.mp4` in the pull request, check `publish_at` in `post.json`, and merge.
   Carousels and images go in the queue the same way: a folder with JPEGs and a `post.json`.
3. **It posts itself.** Merging runs **Schedule posts**, which uploads the media to Buffer and schedules
   the post for `publish_at`. Buffer publishes it on Instagram at that time. A `buffer.json` in the folder
   marks it as scheduled. To change a scheduled post, edit or delete it in Buffer.

`post.json`:

```json
{"type": "carousel", "media": ["1.jpg", "2.jpg"], "caption": "...", "publish_at": "2026-12-21T17:00:00Z"}
```

`type` is `carousel` (2 to 10 JPEGs), `image` (one JPEG) or `reel` (one MP4, optional `cover`, and
`"trial": true` to show it to non-followers first). Times are UTC: 17:00Z is 9 AM Pacific.

## One-time setup

No Facebook account is needed: Buffer connects to Instagram with the Instagram login.

1. **Instagram:** a Creator or Business account (done for @dadmode.app).
2. **Buffer:** sign up at buffer.com (the free plan is enough), then Channels > Connect Instagram >
   Professional, and log in as @dadmode.app.
3. **Buffer API key:** publish.buffer.com/settings/api > create a key.
4. **Repository secrets** (Settings > Secrets and variables > Actions > New repository secret):
   - `BUFFER_API_KEY`: the key from step 3.
   - `RUNWAYML_API_SECRET`: your Runway API key (the same one runway_art.py uses).
5. **Let Actions open pull requests:** Settings > Actions > General > Workflow permissions > tick
   "Allow GitHub Actions to create and approve pull requests".
6. **Test, then switch on:** Actions > **Schedule posts** > Run workflow with mode `check` (signs in and
   lists the Instagram channel), then `dry_run`. When it looks right, add the repository **variable**
   `INSTAGRAM_AUTOPOST` = `on` and run it with `run`. Set the variable to `off` to pause.

## Notes

- Media in `social/queue/` is public on the website as soon as it is merged, a little before it posts.
- The dad talks: a shot with `"says": "..."` gets a lip-synced line and sound effects from Veo 3.1 Fast.
  The voice is described the same way every time (VOICE in make_reel.py), but the model can still drift
  a little between Reels.
- API posts can't use Instagram's trending sounds. Add licensed background music with `--music file.mp3`
  (it plays at a quarter volume under the dad's voice), or post a Reel yourself for a trending sound.
- Buffer's free plan holds 10 scheduled posts per channel at a time. Only posts due in the next 14 days
  are handed over; later ones go out on a later run.
- Runway clips are cached between runs, so rerunning a failed Reel doesn't pay for finished shots.
