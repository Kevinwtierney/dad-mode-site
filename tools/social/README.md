# Dad Mode social: Reels and Instagram auto-posting

Everything runs in GitHub Actions on this repository. Nothing needs a Mac.

```
social/reels/<id>.json      Reel scripts (shots, prompts, on-screen text, caption)
social/queue/<folder>/      Posts waiting to go out: post.json + media (served by GitHub Pages)
social/posted/<folder>/     Posts already on Instagram, with posted.json (link, time)
tools/social/make_reel.py   Script -> Runway clips -> finished 1080x1920 Reel in the queue
tools/social/post_instagram.py  Posts the next due queue item through Instagram's API
```

## How a post goes out

1. **Make it.** Actions > **Make a Reel** > Run workflow, with a script such as
   `social/reels/dad-mode-activated.json`. It costs about $1.70 to $2.30 in Runway credits per Reel
   (talking shots use Veo 3.1 Fast at about $0.15 a second; silent shots use Gen-4 Turbo at $0.05).
   Tick "mock" for a free test with stand-in clips. The run opens a pull request with the Reel.
2. **Approve it.** Watch `reel.mp4` in the pull request, check `publish_at` in `post.json`, and merge.
   Carousels and images go in the queue the same way: a folder with JPEGs and a `post.json`.
3. **It posts itself.** **Instagram post** runs every hour. It posts the oldest item whose
   `publish_at` has passed, at most one post every 20 hours, then moves the folder to `social/posted/`.

`post.json`:

```json
{"type": "carousel", "media": ["1.jpg", "2.jpg"], "caption": "...", "publish_at": "2026-12-21T17:00:00Z"}
```

`type` is `carousel` (2 to 10 JPEGs), `image` (one JPEG) or `reel` (one MP4, optional `cover`, and
`"trial": true` to show it to non-followers first). Times are UTC: 17:00Z is 9 AM Pacific.

## One-time setup

1. **Instagram account:** in the app, Settings > Account type and tools > switch to a Professional account (Creator).
2. **Meta app and token:** at developers.facebook.com, create an app, add the Instagram product, open
   "API setup with Instagram business login", add your Instagram account, and click **Generate token**.
3. **Repository secrets** (Settings > Secrets and variables > Actions > New repository secret):
   - `IG_TOKEN`: the Instagram token from step 2.
   - `RUNWAYML_API_SECRET`: your Runway API key (the same one runway_art.py uses).
   - `SECRETS_PAT`: a fine-grained GitHub token for this repository only, with "Secrets: Read and write".
     The weekly **Renew Instagram token** workflow uses it, because Instagram tokens expire after 60 days.
4. **Let Actions open pull requests:** Settings > Actions > General > Workflow permissions > tick
   "Allow GitHub Actions to create and approve pull requests".
5. **Test, then switch on:** Actions > **Instagram post** > Run workflow with "dry run" ticked. It signs in and
   checks the next post without posting. When it looks right, add the repository **variable**
   `INSTAGRAM_AUTOPOST` = `on` (Settings > Secrets and variables > Actions > Variables). Set it to `off` to pause.

## Notes

- Media in `social/queue/` is public on the website as soon as it is merged, a little before it posts.
- The dad talks: a shot with `"says": "..."` gets a lip-synced line and sound effects from Veo 3.1 Fast.
  The voice is described the same way every time (VOICE in make_reel.py), but the model can still drift
  a little between Reels.
- API posts can't use Instagram's trending sounds. Add licensed background music with `--music file.mp3`
  (it plays at a quarter volume under the dad's voice), or post a Reel yourself for a trending sound.
- GitHub pauses scheduled workflows in a repository with no commits for 60 days. Each post commits, so
  this only matters if the queue runs dry for two months.
- Runway clips are cached between runs, so rerunning a failed Reel doesn't pay for finished shots.
