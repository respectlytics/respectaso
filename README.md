# RespectASO

<p align="center">
  <img src="desktop/assets/RespectASO.iconset/icon_256x256.png" alt="RespectASO" width="128">
</p>

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![macOS](https://img.shields.io/badge/macOS-Download_.dmg-purple?logo=apple&logoColor=white)](https://github.com/respectlytics/respectaso/releases/latest)
[![Version](https://img.shields.io/github/v/release/respectlytics/respectaso?color=purple&label=version)](https://github.com/respectlytics/respectaso/releases/latest)
[![Website](https://img.shields.io/badge/Website-respectaso.com-purple)](https://respectaso.com)

**Free, open-source ASO keyword research tool for macOS. No API keys. No accounts. Your research stays on your Mac.**

RespectASO helps iOS developers research App Store keywords privately. Download the `.dmg`, drag to Applications, and get keyword popularity scores, difficulty analysis, competitor breakdowns, and download estimates, and your research is stored on your Mac, never on a server of ours.

**Website:** [respectaso.com](https://respectaso.com) has the docs, the scoring methodology and RespectASO Pro.

---

## Why RespectASO?

Most ASO tools need accounts and API keys, and send your keyword research to their servers. RespectASO takes a different approach:

- **No API keys or credentials needed**: works out of the box with the public iTunes Search API; connecting Apple Ads for official popularity data is optional
- **Runs on your Mac**: App Store data comes from Apple straight to your computer, never through a server of ours
- **Your research stays on your Mac**: no RespectASO account, and nothing you research is sent to us
- **Open source**: AGPL-3.0 licensed
- **Native Mac app**: download the `.dmg`, drag to Applications, done

## Features

| Feature | Description |
|---------|-------------|
| **Keyword Popularity** | Popularity scores (1-100): a built-in estimate calibrated against Apple's official search-popularity data, or (optionally) Apple's own weekly values via your Apple Ads connection |
| **Difficulty Score** | Competition difficulty analysis across multiple factors with ranking tier breakdowns for Top 5, Top 10, and Top 20 |
| **Ranking Tiers** | Separate difficulty analysis for Top 5, Top 10, and Top 20 positions, because breaking into the top 5 is different from reaching the top 20 |
| **Download Estimates** | Estimated daily downloads per ranking position based on search volume, tap-through rates, and conversion rates |
| **Competitor Analysis** | See the top 10 apps ranking for each keyword with ratings, reviews, genre, release date, and direct App Store links |
| **Country Opportunity Finder** | Scan all 175 App Store storefronts, or the ones you pick, to find which countries offer the best ranking opportunities for your keyword |
| **Multi-Keyword Search** | Research many keywords at once (comma-separated), searched in the background while you work |
| **Multi-Country Search** | Search the same keyword across multiple countries simultaneously |
| **App Rank Tracking** | Add your apps and see where you rank for each keyword alongside competitor data |
| **Search History** | Browse past keyword research with sorting, filtering, and expandable detail views |
| **CSV Export** | Export your keyword research data for use in spreadsheets |
| **ASO Targeting Advice** | Automatic keyword classification (Sweet Spot, Good Target, Supporting, Worth Climbing, Low Volume) based on opportunity scoring |

<p align="center">
  <img src="https://respectaso.com/static/images/screenshots/dashboard-1160.jpg" alt="RespectASO's keyword table: popularity, difficulty, download estimates and the rank of your app for each keyword" width="820">
</p>

## RespectASO Pro in the Mac app

| Feature | Description |
|---------|-------------|
| **AI Niche Researcher** | The best keywords in any niche, with a title and subtitle that target them |
| **AI Competitor Analyzer** | Which of a rival's keywords your app can win |
| **ASO Score Simulator** | What a new title, subtitle and keyword field will bring, before you ship it |
| **Rival Tracker** | The day a rival passes you for a keyword you care about |
| **Store autopilot** | One click drafts your App Store page in every language from the keywords you track, applies it in App Store Connect after your approval, and never submits to App Review |
| **Store results** | Proceeds in one currency, downloads, conversion, countries, sources and what each release and change did, for one app or all of them, with findings in plain sentences |
| **Review replies** | Every review answered in the reviewer's language, written by you or drafted from your app's store page |
| **Google Play** | Your Google Play apps beside the App Store: searches, store page, installs and earnings, reviews, app health and rivals, from your own Play Console |
| **MCP server** | Claude, Cursor, VS Code and other assistants use all of it from the chat |

<p align="center">
  <img src="https://respectaso.com/static/images/screenshots/store_results-896.jpg" alt="The Results tab: proceeds, downloads and conversion with their change, what stands out, and a day by day chart with releases marked" width="820">
</p>

More at [respectaso.com/pro](https://respectaso.com/pro/).

## Quick Start

### 1. Download

**[Download RespectASO.dmg](https://github.com/respectlytics/respectaso/releases/latest)** (macOS 12+, Apple Silicon)

### 2. Install

Open the `.dmg` and drag **RespectASO** into your **Applications** folder.

### 3. Launch

Open RespectASO from Applications (or Spotlight: ⌘ Space → "RespectASO"). The app window opens automatically: type a keyword, select a country, and click Search.

> **First launch:** If macOS shows a security dialog, right-click the app → Open → Open. This is only needed once; the app is code-signed and notarized by Apple.

### Updating

When an update is available, a banner appears on the Dashboard with release notes and a **Download Update** button. Download the new `.dmg`, drag to Applications (replace the old version), and relaunch. Your data is preserved: it lives in `~/Library/Application Support/RespectASO/`, separate from the app bundle.

### Data Location

Your keywords, search history, and settings are stored at:

```
~/Library/Application Support/RespectASO/
```

This data survives app updates and deletions. Delete this folder only if you want a completely fresh start.

<details>
<summary><strong>Docker</strong></summary>

Docker runs RespectASO's keyword research, difficulty scoring and rank tracking in your browser. The AI tools, the Store autopilot and the MCP server run in the Mac app above.

#### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) installed and running

#### Install via Docker

```bash
git clone https://github.com/respectlytics/respectaso.git
cd respectaso
docker compose up -d
```

Open **[http://localhost](http://localhost)** in your browser.

#### Updating (Docker)

```bash
cd respectaso
git pull
docker compose down
docker compose build --no-cache
docker compose up -d
```

#### Migrating from Docker to Native App

Your existing data carries over. Run this one-time migration:

```bash
curl -fsSL https://raw.githubusercontent.com/respectlytics/respectaso/main/desktop/migrate-from-docker.sh | bash
```

Then install the native app and verify your data is intact. Once confirmed:

```bash
docker compose down     # Stop the container
docker compose down -v  # Also remove the volume (only after confirming native app works)
```

</details>

## How Scoring Works

RespectASO uses the public **iTunes Search API** plus, when you choose to connect it, the official **Apple Ads Platform API** with your own API key. When the iTunes Search API fails, RespectASO reads the same search on Apple's public App Store search page instead. From the page it takes only the list of apps in Apple's order, and looks up their details through the iTunes Search API as usual. No private APIs, no paid data services.

### Popularity Score (1-100)

Estimates how frequently a keyword is searched by analyzing multiple signals from iTunes Search results, including the number and quality of competing apps, keyword relevance patterns, and market depth. Higher scores mean more people are searching for that keyword.

### Difficulty Score (1-100)

Estimates how hard it would be to rank for a keyword by evaluating competition strength across factors like existing app ratings, market dominance, publisher diversity, and content relevance.

**Tiers:** Very Easy (&lt;16) · Easy (16-35) · Moderate (36-55) · Hard (56-75) · Very Hard (76-90) · Extreme (91+)

### Download Estimates

Estimates daily downloads per ranking position based on search volume, expected tap-through rates by position, and install conversion rates. Results are shown as ranges with tier breakdowns for Top 5, Top 6-10, and Top 11-20.

For full methodology details, visit the **Methodology** page inside the app or explore the [source code](https://github.com/respectlytics/respectaso).

## Configuration

<details>
<summary><strong>Custom Local Domain (Docker only)</strong></summary>

If running via Docker, you can use a cleaner URL. Add this to your `/etc/hosts` file:

```bash
sudo sh -c 'echo "127.0.0.1  respectaso.private" >> /etc/hosts'
```

Then access the tool at **[http://respectaso.private](http://respectaso.private)**

The `.private` TLD is reserved by [RFC 6762](https://www.rfc-editor.org/rfc/rfc6762) and avoids conflicts with macOS mDNS resolution (unlike `.local`).

</details>

## Tech Stack

- **Python 3.14** + **Django 6.1**
- **pywebview**: native macOS WebKit window
- **SQLite**: local single-user database
- **wsgiref**: built-in Python WSGI server
- **WhiteNoise**: efficient static file serving
- **Tailwind CSS**: dark theme UI, compiled locally with no CDN, so styling works offline
- **PyInstaller**: macOS `.app` bundle

## Privacy

RespectASO is designed with privacy as a core principle:

- **A native Mac app**: it runs on your machine and keeps your research there
- **No accounts**: no registration, no login, no user tracking
- **Where your data goes**: the app's calls go to Apple, for App Store data and, with your own key, Apple Ads; and to respectaso.com, to see whether a new version is out. Once a day the app asks respectaso.com for the newest version; it sends its version, edition and macOS version, nothing else.
- **No API keys required**: the public iTunes Search API needs no credentials; the optional Apple Ads connection uses your own key, which stays on your Mac
- **No middleman**: App Store data comes straight from Apple to your machine, never through a RespectASO server
- **Your data stays yours**: keyword research, competitor analysis and search history are stored on your Mac, not on any server of ours

We built RespectASO because we believe developers should be able to research keywords without handing their competitive intelligence to a third party.

## Our other products

- [Respectlytics](https://respectlytics.com/?ref=respectaso-github): privacy-first mobile app analytics for iOS and Android that finds your conversion paths and drop-offs from five fields per event, with no user IDs and no device IDs.
- [Prokoll](https://prokoll.com/?ref=respectaso-github): private meeting notes that stay on your Mac, with who said what, and no account, no cloud and no bot in the call.
- [Therese AI](https://thereseai.com/?ref=respectaso-github): daily content intelligence for a business's marketing, turning the news from the authorities and trade press in your field into post ideas, each with its source.

## License

[AGPL-3.0](LICENSE): free to use, modify, and distribute. If you modify and deploy RespectASO as a service, you must share your changes under the same license.

The interface icons are from [Heroicons](https://github.com/tailwindlabs/heroicons) (MIT License, Copyright (c) Tailwind Labs, Inc.); the licence text is in [aso/icons.py](aso/icons.py).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## Security

See [SECURITY.md](SECURITY.md) for reporting vulnerabilities.

## Contact

[respectaso@loheden.com](mailto:respectaso@loheden.com)

---

**Built by [Respectlytics](https://respectlytics.com/?ref=respectaso-github)**: privacy-focused mobile analytics for iOS & Android. We help developers avoid collecting personal data in the first place.
