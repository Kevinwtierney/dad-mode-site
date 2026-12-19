# Dad Mode website

The public site for Dad Mode: a coming-soon page with a waitlist, plus the three pages App Store Connect asks for.

| Page | Path | Used for |
| --- | --- | --- |
| Home and waitlist | `index.html` | Marketing URL |
| Privacy Policy | `privacy/` | Privacy Policy URL (required) |
| Terms of Use | `terms/` | Terms link required on the paywall and in the App Store description for subscriptions |
| Support | `support/` | Support URL (required) |

Plain HTML and CSS. No build step, no cookies, no analytics, no third-party scripts or fonts. Every link is relative, so the same files work at `https://<user>.github.io/<repo>/` today and at a custom domain later.

> **The Privacy Policy and Terms are templates written to match the app's design, not legal advice.** Have them checked before launch, and update them whenever the app starts collecting something new.

## Site details

Support email kevin@tierneydesignsco.com, publisher Tierney Designs, governing law California. To change one, search and replace it across the HTML files and `assets/config.js`.

## Keep the pages true to the app

The Privacy Policy describes the v1 design. If any of these change, update `privacy/index.html` and the App Store privacy label together:

- Health data is read on the phone and never sent to the server or stored in iCloud.
- The server (Supabase) gets only: an anonymous account id (session kept in iCloud Keychain), handle, avatar, level, weekly XP, workouts counted, hidden flag. No name, email or Apple ID.
- iCloud sync covers game progress and settings only (DadProfile, XPEvent, BadgeUnlock) (App Review guideline 5.1.3(ii) bans personal health information in iCloud).
- Food: search runs on the bundled USDA database (offline); scanned barcodes go straight from the phone to Open Food Facts.
- Analytics: none yet (add to the policy and privacy label before shipping any). Crash reports via Xcode Organizer.
- Purchases: StoreKit 2 on device, no server receipt check.
- Account deletion lives at Me > Account > Delete account (Apple requires in-app deletion).
- In-app paths quoted on the Support page (Me > Handle, Me > Game settings > Hide me from leaderboards, Restore Purchases on the Pro screen) should match the real app.

## Hosting on GitHub Pages (free)

GitHub Pages is free only for **public** repositories on a free account, and the app repo is private. So the site lives in its own public repo, which holds only these files.

1. Create a public repo (for example `dad-mode-site`) and push the contents of this folder to its `main` branch.
2. In that repo: **Settings > Pages > Build and deployment**, Source **Deploy from a branch**, Branch **main**, folder **/ (root)**. Save.
3. After a minute the site is at `https://<user>.github.io/dad-mode-site/`.

The `.nojekyll` file tells Pages to serve the files as they are.

## Pointing a custom domain at it later

1. Buy the domain.
2. In the site repo: **Settings > Pages > Custom domain**, enter it (for example `dadmode.app`) and save. GitHub adds a `CNAME` file to the repo.
3. At the registrar, add DNS records:
   - Apex (`dadmode.app`): four `A` records to `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` (and optionally `AAAA` to `2606:50c0:8000::153`, `2606:50c0:8001::153`, `2606:50c0:8002::153`, `2606:50c0:8003::153`).
   - `www`: a `CNAME` to `<user>.github.io`.
4. Once the certificate is issued, tick **Enforce HTTPS**.
5. Verify the domain under your GitHub account's **Settings > Pages** so nobody else can claim it.
6. Email: most registrars (Porkbun, Namecheap, Cloudflare) forward `support@yourdomain` to your Gmail for free.

No files on the site need to change.

## Waitlist: Google Sheet (free, recommended for now)

Sign-ups go into a Google Sheet in the Tierney Designs Google Workspace.

1. In Google Drive, create a Sheet named **Dad Mode waitlist**.
2. In the Sheet: **Extensions > Apps Script**. Delete the sample code, paste all of `tools/waitlist-apps-script.gs`, and click Save.
3. **Deploy > New deployment**, click the gear and pick **Web app**. Set **Execute as: Me** and **Who has access: Anyone**. Click **Deploy**, then allow access when Google asks.
4. Copy the **Web app URL** (ends in `/exec`) into `waitlistScriptUrl` in `assets/config.js`, and push.

New sign-ups appear as rows (email, date, which form). Duplicates are skipped. If you edit the script later, use **Deploy > Manage deployments > Edit > Version: New version** so the URL stays the same.

## Waitlist: Supabase (alternative)

If `waitlistScriptUrl` is empty and Supabase is set, sign-ups go to Supabase. If neither is set, the form opens a pre-filled email to the support address.

1. Create a free project at supabase.com (the same one the app's leaderboard will use).
2. In **SQL Editor**, run:

   ```sql
   create table public.waitlist (
     id bigint generated always as identity primary key,
     email text not null unique
       check (length(email) <= 254 and email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
     source text check (length(source) <= 20),
     created_at timestamptz not null default now()
   );

   alter table public.waitlist enable row level security;

   -- Anyone can add an email. Nobody can read, change or delete rows with the public key.
   create policy "anyone can join the waitlist"
     on public.waitlist for insert to anon
     with check (true);
   ```

3. From **Project Settings > API**, copy the Project URL and the `anon` public key into `assets/config.js`.
4. See sign-ups in **Table Editor > waitlist**, or export them as CSV for the launch email.

The anon key is meant to be public. Row-level security limits it to inserts on this table, and there is no read policy, so the list can't be downloaded from the site.

## Design

The site uses the app's default Dad Mode theme (near-black, olive hero cards, glowing lime; tokens from `DMTheme.dadMode` in the app repo). Headlines are self-hosted, subset WOFF2 copies of the app's Barlow Condensed (SIL Open Font License, text in `assets/fonts/`); body text is the system font, like the app.

Art comes from the app's asset catalog: the five rank dads (`LevelDads/dad-1..5`) as `assets/img/dad-*.webp`, six badges as `assets/img/badges/*.webp`, and the power-button icon (`brand/icon-power.png`) for the favicon, touch icon and the waitlist icon. `assets/og-image.png` is the 1200x630 share image.

The phone on the home page is an HTML mock of the Today tab (greeting and streak, week strip, mission card with the dad breaking out over the top, Fuel and Steps tiles, floating tab bar with the + button). Edit it in `index.html` when the app changes.

## Cache busting

Pages link `style.css`, `config.js` and `waitlist.js` with a `?v=YYYYMMDD` query. When you change one of those files, bump the date in every HTML file (`grep -rn "?v=" --include=*.html .`). Otherwise visitors whose browser cached the old file will see the new pages with old styles.
