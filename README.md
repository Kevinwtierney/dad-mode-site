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
- The server (Supabase) gets only: Sign in with Apple identifier, handle, avatar, level, weekly XP, workouts counted. No name or email.
- iCloud sync covers game progress and settings only (App Review guideline 5.1.3(ii) bans personal health information in iCloud).
- Food lookups: search words and barcodes go to a Supabase function that calls USDA; barcodes may go straight to Open Food Facts.
- Analytics: TelemetryDeck only. Crash reports via Xcode Organizer.
- Purchases: StoreKit 2 on device, no server receipt check.
- Account deletion lives at Settings > Account > Delete account (Apple requires in-app deletion).
- Settings paths quoted in the Support page (Settings > Leaderboard, Settings > Dad Mode Pro > Restore Purchases) should match the real app.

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

## Waitlist (Supabase, free)

Until Supabase is set up, the form opens a pre-filled email to the support address. To store sign-ups instead:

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
