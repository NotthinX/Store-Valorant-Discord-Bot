# Valorant Shop Checker — Discord Bot

Lets each Discord user check their own Valorant daily store with `/shop`,
and optionally get it auto-posted every day when it refreshes.

## ⚠️ Read before using

- This uses **unofficial, reverse-engineered Riot endpoints** — there is
  no public Valorant API for this. Endpoints can change or break at any
  time, and connecting third-party tools to your Riot account is outside
  Riot's supported use and carries some account risk. Use on your own
  account, at your own discretion.
- Login uses Riot's **own official login page** in your browser (the
  same OAuth flow the Valorant client itself uses) — your username and
  password never touch this bot at any point, only the short-lived token
  Riot hands back afterward.
- That token is still sensitive — the bot stores it **encrypted** with
  `cryptography.Fernet`. Keep `ENCRYPTION_KEY` and `bot_data.db` private
  and never commit them to a public repo.
- Because there's no cookie session (login happens in your own browser,
  not on the bot's server), tokens expire after **about an hour** and
  can't be silently refreshed — `/shop` will tell you to `/login` again
  when that happens. Daily auto-posting (`/autopost`) is best-effort: it
  only works if you happen to log in again shortly before your store
  resets.
- `/login` only works in a DM with the bot (not in a server channel), so
  the flow stays private.

## Setup

1. Create a Discord application & bot at
   https://discord.com/developers/applications, enable it, and copy the
   bot token.
2. Install dependencies:
   ```bash
   python -m venv .venv
   source .venv/bin/activate      # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Copy the env template and fill it in:
   ```bash
   cp .env.example .env
   ```
   - `DISCORD_TOKEN` — from step 1
   - `ENCRYPTION_KEY` — generate your own:
     ```bash
     python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
     ```
4. Invite the bot to your server with the `applications.commands` and
   `bot` scopes (Send Messages, Use Slash Commands permissions).
5. Run it:
   ```bash
   python bot.py
   ```

## Commands

| Command | Where | What it does |
| --- | --- | --- |
| `/login` | DM only | Gives you a "log in on Riot's site" button, then a form to paste the resulting URL back |
| `/shop` | Anywhere | Shows your current daily store (reply is private/ephemeral) |
| `/autopost enabled:true` | Any channel | Auto-posts your shop in that channel when it refreshes (best-effort, see note above) |
| `/logout` | Anywhere | Deletes your saved session |

### Logging in, step by step

1. Run `/login` in a DM with the bot.
2. Click **"1. Log in on Riot's site"** — this opens `auth.riotgames.com`
   in your real browser. Log in like you normally would (this bot never
   sees your password).
3. Riot redirects you to a `localhost` page that fails to load — that's
   expected, ignore the error. The tokens you need are sitting in the
   address bar's URL, not the page content.
4. Copy the **entire URL** from the address bar.
5. Back in Discord, click **"2. Paste the URL I got back"** and paste it
   into the form.

## How it works

- `riot_client.py` — logs in to Riot via the same cookie-based RSO flow
  the game client uses, then calls the storefront API for your daily
  offers. Sessions are silently refreshed (`reauth`) using saved cookies
  instead of asking for your password again.
- `assets.py` — caches skin/bundle names and images from the free public
  [valorant-api.com](https://valorant-api.com) dataset.
- `storage.py` — encrypts each user's session with `cryptography.Fernet`
  before writing it to a local SQLite file.
- `bot.py` — the Discord bot itself (slash commands + a 30-min loop that
  checks whether each user's store just refreshed).

## Known limitations / things to harden if you go public

- SQLite is fine for a personal/small-group bot; move to Postgres if you
  scale past a handful of users.
- `X-Riot-ClientVersion` is fetched live from valorant-api.com — if Riot
  changes how they validate it, storefront calls may start failing.
- There's no rate limiting on `/shop` — add a cooldown if you open this
  up beyond a small friend group.
- Consider deleting sessions automatically after N days of inactivity.
