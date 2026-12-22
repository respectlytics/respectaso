"""In-app release notes - the single source of truth for "What's New".

RELEASE RULE (enforced by aso/tests/test_whats_new.py): the NEWEST entry's
version MUST equal core.settings.VERSION. Bumping VERSION without adding
that release's entry fails the test suite, so a release can never ship
without updated notes. The GitHub release body is generated from the same
entry (``manage.py release_notes --markdown``), so the in-app page and the
GitHub release can never drift apart.

Entry schema (newest first):
    version   "2.22.0" - must match settings.VERSION for the newest entry
    date      "YYYY-MM-DD" (release date)
    title     short benefit-first headline (no version prefix)
    kind      "feature" (first release of a minor/major - full card, may
              trigger the update notice) or "patch" (compact one-liner,
              never triggers the notice)
    notice    optional bool - overrides the kind-based notice decision
    sections  [{"heading": str, "intro": [str], "items": [str]}] - values
              may carry minimal inline HTML (<strong>, <em>, <code>, <a>)

Content rules: user-facing-docs.instructions.md applies verbatim - benefit
first, no engineering trivia, no test counts, no internals.

The update notice ("Updated to X - see what's new") shows once after an
update to a new MINOR or MAJOR version and disappears when the user opens
the What's New page or dismisses it. Patch updates are absorbed silently.
Fresh installs never see the notice.
"""

import logging
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

_LAST_SEEN_FILENAME = "whats_new_last_seen.txt"


# Newest first. See the module docstring for the schema and rules.
RELEASES = [{'version': '3.5.1',
  'date': '2026-12-22',
  'title': 'New versions download inside the app',
  'kind': 'patch',
  'sections': [
      {'heading': 'Updates',
       'items': [
           'Download Update brings the new version straight into your Downloads folder, ready to install.',
           'The notes link in the update bar opens What\'s New inside the app.',
           'This version also includes security updates.',
       ]},
  ]},
 {'version': '3.5.0',
  'date': '2026-12-22',
  'title': 'Google Play beside the App Store',
  'kind': 'feature',
  'sections': [
      {'heading': 'Google Play',
       'intro': [],
       'items': [
           'Connect your Google Play account in Settings, in five steps that use Google\'s own words.',
           'An app on both stores is one app on Apps, with its downloads from both stores added up.',
           ('Get found drafts your Google Play title and descriptions, sends them to Google Play with one '
            'click, and Restore puts any of them back.'),
           'Write What\'s new for your next release and choose your store images from the Store page tab.',
           'Keywords shows the searches that bring people to your Google Play listing, with the installs each one brings.',
           'Read and answer reviews from both stores in one place, and see what reviewers mention most.',
           'App health shows your crash and not responding rates against Google\'s limits, by phone and by version.',
           'Sales & growth shows installs, store visitors, earnings and subscriptions for Google Play and for both stores.',
           'Rival Tracker and Discover follow your rivals on Google Play too, and suggest rivals by other developers only.',
       ]},
      {'heading': 'Your languages, your choice',
       'items': [
           ('Choose which languages a draft rewrites and which new ones it adds, from one to all of them, '
            'on both stores. RespectASO keeps your choice for each app.'),
       ]},
      {'heading': 'Your AI assistant',
       'items': [
           ('Your assistant can now add and remove apps, choose your languages, keep your Google Play page, '
            'answer reviews on both stores and much more, right where you work.'),
       ]},
      {'heading': 'Everywhere',
       'items': [
           'Anything you hide or close stays hidden, on every page and after a restart.',
           'Every rating and installs figure says which period it covers.',
           'How it works cards fold to a link beside the title once you know them.',
           'Settings open from the gear in the Mac app\'s toolbar.',
           'Opening a newer RespectASO while an older one runs starts the newer one.',
       ]},
  ]},
 {'version': '3.4.3',
  'date': '2026-12-13',
  'title': 'A clearer Apps page',
  'kind': 'patch',
  'sections': [
      {'heading': 'Apps',
       'items': [
           'Get set up shows App Store Connect and your AI as done as soon as they are connected.',
           'The sample of what each app\'s row can show closes with its X and stays closed.',
       ]},
  ]},
 {'version': '3.4.2',
  'date': '2026-12-12',
  'title': 'Connecting App Store Connect, clearer at every step',
  'kind': 'patch',
  'sections': [
      {'heading': 'App Store Connect',
       'items': [
           'A vendor number copied from Apple\'s page connects as it is.',
           ('When Apple does not confirm your vendor number, your key stays connected for your store page, '
            'the screen shows the number with Apple\'s own answer, and your sales start by themselves once '
            'Apple confirms it.'),
           'Check keys keeps your keys when Apple is busy and tells you to try again.',
           'Your year of sales comes in even when Apple cannot send a single day, and that day follows later.',
       ]},
      {'heading': 'Help when something goes wrong',
       'items': [
           ('An unexpected error says in one line what happened, with Copy details to send us, so we can '
            'see what happened.'),
       ]},
  ]},
 {'version': '3.4.1',
  'date': '2026-12-12',
  'title': 'Every tip opens whole',
  'kind': 'patch',
  'sections': [
      {'heading': 'Easier to read',
       'items': [
           ('Every tip, on Popularity, Downloads, the difficulty tiles and the charts, opens in one '
            'look and stays whole inside the window, also above an open dialog.'),
           ('Internal software packages are updated to latest versions to ensure better performance '
            'and long term maintainability.'),
       ]},
  ]},
 {'version': '3.4.0',
  'date': '2026-12-08',
  'title': 'Your brand in every suggestion, and AI that runs when you start it',
  'kind': 'feature',
  'sections': [
      {'heading': 'Your brand and your words',
       'intro': [],
       'items': [
           ('Choose where your brand goes in the names the AI suggests, at the end, at the front or '
            'left out, and every suggestion keeps it there.'),
           'List words you never want in your store text, and the AI leaves them out in every language.',
           'Keywords you took out of a version stay out of new suggestions for it.',
           'Suggested names keep the colon spacing your current name uses.',
           'Vietnamese keywords stay whole search terms.',
       ]},
      {'heading': 'You decide when AI runs',
       'items': [
           'Every AI run starts with your click, so you only pay for the runs you ask for.',
           ('A new version in App Store Connect brings a suggestion to draft new store text, and the '
            'draft starts when you choose.'),
           ('A run cut short when RespectASO quits waits for you, and Retry carries on from where it '
            'stopped.'),
           ('Rival Tracker reminds you, at most once a week, when new complaints wait to be summarized. '
            'Turn the reminder off whenever you like, and summarize again at any time.'),
       ]},
  ]},
 {'version': '3.3.1',
  'date': '2026-12-04',
  'title': 'Improved keyword popularity',
  'kind': 'patch',
  'sections': [
      {'heading': 'Improved',
       'items': [
           'Improved keyword popularity calculations.',
       ]},
  ]},
 {'version': '3.3.0',
  'date': '2026-12-04',
  'title': 'Popularity that fits every country',
  'kind': 'feature',
  'sections': [
      {'heading': 'Popularity in every country',
       'intro': [],
       'items': [
           ('Popularity reads on each country\'s own scale, the way Apple scores it, so numbers '
            'outside the United States sit much closer to Apple\'s own.'),
           ('Opportunity, downloads and keyword tags outside the United States follow the same '
            'scale.'),
           ('A keyword the App Store never suggests as people type, such as a run of random letters, '
            'gets no popularity and the Low Volume tag.'),
           ('Keywords typed without accents count apps whose names carry them, so '
            '<em>pocasi</em> counts an app named <em>Počasí</em>.'),
           ('With Apple Ads connected, Apple\'s popularity comes in for every country Apple covers, '
            'smaller countries included, not only the ones you track.'),
       ]},
      {'heading': 'Smoother',
       'items': [
           'Sales &amp; growth brings in yesterday\'s numbers as soon as Apple publishes them.',
           ('When OpenRouter stops a run, RespectASO names the limit that stopped it, such as your '
            'key\'s own credit limit, and what to do next.'),
       ]},
  ]},
 {'version': '3.2.2',
  'date': '2026-11-22',
  'title': 'Settings → AI shows that your AI is ready',
  'kind': 'patch',
  'sections': [
      {'heading': 'Smoother',
       'items': [
           ('Settings → AI shows at a glance whether your AI model passed its test, and that your '
            'API key is saved.'),
           'Your saved API keys and your chosen AI provider stay as you left them while RespectASO works in the background.',
       ]},
      {'heading': 'Clearer',
       'items': [
           ('Methodology says plainly that, with your own AI endpoint, your keywords and app details '
            'go to the address you entered and nowhere else.'),
       ]},
  ]},
 {'version': '3.2.1',
  'date': '2026-11-18',
  'title': 'Numbers read as you expect',
  'kind': 'patch',
  'sections': [
      {'heading': 'Easier to read',
       'items': [
           'Numbers such as 1.5 and 1,234 read as you expect, everywhere in the app.',
           'Every page uses the full width of the window, with the same edges from tab to tab.',
           'Keyword tags, notes and buttons carry clear icons.',
           'The tools on each keyword row are always in sight.',
           'Download ranges in the keyword mix read in words, such as 36 to 355 more a day.',
       ]},
      {'heading': 'Smoother',
       'items': [
           'In Countries, every row of a finished scan opens and tracks as you expect.',
           'Adding an app and long tables fit narrow windows.',
       ]},
  ]},
 {'version': '3.2.0',
  'date': '2026-11-18',
  'title': 'Apps, your new home page, and Store for your own apps',
  'kind': 'feature',
  'sections': [
      {'heading': 'Every app and what it needs, in one place',
       'intro': [],
       'items': [
           ('<strong>Apps</strong> is the new home: each app\'s downloads, proceeds and keyword '
            'ranks, and what it needs next.'),
           ('One <strong>To do</strong> list tells you what each app needs. Close a line and it '
            'stays closed until something changes.'),
           ('<strong>Get set up</strong> shows everything you can connect in one row, and what is '
            'still missing.'),
           ('Your Mac tells you when an app needs you, at most once a day, with one switch to turn '
            'it off.'),
           'Help has a new page, <strong>Your routine</strong>.',
       ]},
      {'heading': 'Store, a new section for your own apps',
       'intro': [('Connect App Store Connect once, and RespectASO works on your own store page.')],
       'items': [
           ('<strong>Get found</strong> writes new store text aimed at the searches that fit your '
            'app, in every language you choose. You approve every change and can put any field '
            'back.'),
           ('<strong>Simulator</strong> fills in your subtitle and keywords from your store page, '
            'and <strong>Use on my store page</strong> sends what you picked straight to Get '
            'found.'),
           ('<strong>Custom product pages</strong> give each kind of search its own store page, with the '
            'screenshots and words that fit it.'),
           ('<strong>Sales &amp; growth</strong> shows what you earn, where your downloads come '
            'from, and what changed after each release or store change.'),
           ('<strong>Reviews</strong> lets you answer every review in the reviewer\'s language, '
            'with a draft from your AI.'),
       ]},
      {'heading': 'Your AI assistant',
       'intro': [],
       'items': [
           ('Ask Claude Desktop, Cursor or another AI assistant what to do today, about your store '
            'page, sales and reviews, and have it draft store text, custom product pages and '
            'replies.'),
       ]},
      {'heading': 'Runs',
       'intro': [],
       'items': [
           'Each keyword of an AI run shows up as soon as it is scored.',
           '<strong>Run tonight</strong> starts a run while you sleep.',
       ]},
      {'heading': 'Also new',
       'intro': [],
       'items': [
           ('Apple\'s newest store languages, such as Bangla, Tamil and Urdu, are in every '
            'language list.'),
       ]},
  ]},
 {'version': '3.1.2',
  'date': '2026-10-15',
  'title': 'Security updates, and Rival Tracker review counts taken from the reviews themselves',
  'kind': 'patch',
  'sections': [
      {'heading': 'Security',
       'items': [
           ('<strong>RespectASO now runs on Django 5.2</strong>, a version of its web framework that '
            'still receives security fixes, and the libraries it relies on are updated to their '
            'patched versions, in the Mac app and the Docker edition alike.'),
       ]},
      {'heading': 'Fixed',
       'items': [
           ('<strong>The number beside each complaint in the Rival Tracker</strong> is now counted '
            'from the reviews that raise it, and the apps it names are the apps of those reviews. '
            'Before, both came from the AI\'s own estimate. A summary made before this update shows '
            'its complaints without a number until the next one.'),
           ('Your AI assistant can check an opportunity scan with the scan number it was given; '
            'that call could be refused before.'),
           ('When your AI assistant sends something a tool does not take, it now gets a short answer '
            'saying what to send.'),
       ]},
  ]},
 {'version': '3.1.1',
  'date': '2026-10-08',
  'title': 'RespectASO opens right away, and deleted keywords free their disk space',
  'kind': 'patch',
  'sections': [
      {'heading': 'Fixed',
       'items': [
           ('<strong>The window could stay empty at startup</strong> until RespectASO was quit '
            'and opened again, for example right after your Mac woke from sleep (issue #27). It '
            'now opens right away, even when the network is slow.'),
           ('Tracked keywords no longer miss their daily update when other tasks run at the '
            'same time, such as a search or your AI assistant.'),
       ]},
      {'heading': 'Disk space and startup',
       'items': [
           ('<strong>Deleting tracked keywords now frees their disk space on your Mac.</strong> '
            'The first start after this update makes your data take only the space it needs, '
            'once; with a large history that takes a few seconds.'),
           ('While RespectASO gets your data ready, the window says so. If it ever cannot '
            'start, it shows what to send us and gives you the buttons to do it.'),
       ]},
  ]},
 {'version': '3.1.0',
  'date': '2026-10-08',
  'title': 'Track keywords straight from the AI tools, and your own tasks go ahead of the daily update',
  'kind': 'feature',
  'sections': [
      {'heading': 'Track keywords from the AI tools (Pro)',
       'intro': [],
       'items': [
           ('Every <strong>Keywords</strong> tab and <strong>Suggested Metadata</strong> table in the '
            'AI Researcher, the AI Competitor and the ASO Score Simulator has a tick column. Tick the '
            'keywords you want, choose <strong>Track these keywords</strong> and pick one of your apps '
            'or <strong>All apps</strong>: they are added to Tracked Keywords in the run\'s country, '
            'with fresh numbers and the picked app\'s rank.'),
           'Your ticks stay while you sort, filter and switch between the two tabs.',
       ]},
      {'heading': 'Your tasks come first',
       'intro': [],
       'items': [
           ('A keyword search, a country scan or an AI run you start while your tracked keywords are '
            'updating no longer waits for the update to finish. The update pauses and carries on '
            'from the same keyword when your tasks are done.'),
           ('<strong>Activity</strong> shows the pause within a few seconds, such as "Updating tracked '
            'keywords: paused at 4 of 13", and a search you start on a page now shows there too.'),
           ('Rival Tracker goes ahead of the tracked keywords update, and its first check after you '
            'add keywords or rivals runs straight through.'),
       ]},
      {'heading': 'Fixed',
       'intro': [],
       'items': [
           ('Closing Claude Desktop while your AI assistant was running a task no longer leaves the '
            'app\'s searches, AI runs or the daily update waiting until you restart RespectASO.'),
           ('<strong>See details</strong> on a failed AI run opens the run and says why it failed, '
            'with Retry, instead of "Couldn\'t open this run".'),
       ]},
      {'heading': 'Look and feel',
       'intro': [],
       'items': [
           'Text is set in Schibsted Grotesk, the typeface of respectaso.com, and the dashboard\'s chart labels use it too.',
       ]},
  ]},
 {'version': '3.0.0',
  'date': '2026-10-03',
  'title': 'A redesigned RespectASO, Rival Tracker, and a keyword table that keeps itself current',
  'kind': 'feature',
  'sections': [
      {'heading': 'A new look, built around what you do',
       'intro': [('Every screen is redesigned: four sections in the top bar, pages made of clear '
                  'cards, and fewer words that say more.')],
       'items': [
           ('The top bar has <strong>Keywords</strong>, <strong>Discover</strong>, '
            '<strong>Metadata</strong> and <strong>Rivals</strong>. Discover holds the AI Researcher, '
            'AI Competitor, Top Terms and <strong>Countries</strong> (the Opportunity Finder), and '
            'reopens the tab you used last.'),
           'Search History is now <strong>Tracked Keywords</strong>, everywhere.',
           ('<strong>Get set up</strong> walks you through adding your app, tracking your first '
            "keywords, Apple's own popularity numbers and, with Pro, an AI provider."),
           ('Help holds <strong>How the scores work</strong>, <strong>What\'s new</strong> and '
            '<strong>Install and update</strong>; Settings has one tab per topic.'),
           'Every app picker shows each app\'s logo and remembers the app you picked last.',
           'A page you open from a button elsewhere has a Back link to where you came from.',
           'Text is set in Inter on every Mac, small text is easier to read, and every page uses the same buttons, links and cards.',
       ]},
      {'heading': 'Rival Tracker (Pro)',
       'intro': [('Follow your app against up to 10 rivals in up to 3 countries. Every day RespectASO '
                  'tells you in plain words what changed since yesterday.')],
       'items': [
           ('<strong>Since yesterday</strong>: who entered or left the top 10 on your keywords, when '
            'your app fell 5 places or more, which rival shipped an update and whose ratings jumped.'),
           ('<strong>Keywords</strong>: your rank and each rival\'s side by side, sorted by any column. '
            '<strong>Trend</strong> opens a chart up to 13 months back; point at a day to see every '
            "app's rank with its logo."),
           '<strong>Ratings</strong> side by side, with each app\'s new ratings this week.',
           ('<strong>What their users complain about</strong>: a weekly summary of the rivals\' 1 to 3 '
            'star reviews by your own AI provider, with what your app could answer.'),
           ('Set it up on one screen: take keywords from Tracked Keywords or let <strong>Suggest '
            'keywords</strong> find them in your title, subtitle and keyword field, and add rivals by '
            'name or App Store link. New keywords get their scores right away and every day after.'),
           'A Mac notification once a day, if you turn it on in Settings, Mac App.',
           'Your AI assistant can read and manage it through eight new MCP tools.',
       ]},
      {'heading': 'Tracked Keywords',
       'intro': [],
       'items': [
           ('The table updates itself after a search, during the daily update, from another window '
            'and from your AI assistant; a changed row blinks.'),
           ('Click a row for its detail: the Insight in one sentence, when it was checked, how hard it '
            'is to reach, the downloads chart, the top apps and the trend.'),
           ('<strong>Labels</strong> (issue #25): tick keywords and choose Labels to group them your '
            'own way, such as seasonal or competitor, then filter by them. The CSV export has a '
            'Labels column.'),
           ('The same keyword in the same country shows the same numbers for every app, and each app '
            'keeps its own rank.'),
           ('Every screen shows the same day\'s numbers for a keyword. On the first day after this '
            'update, some difficulty and Opportunity scores move once, most by a point or two.'),
           'Days follow your own time zone, and times show in your own clock.',
           ('<strong>Check other countries</strong> in a keyword\'s detail opens Countries with the '
            'keyword filled in.'),
           'Top Terms (Pro): filters apply as you choose them, and each list of movers shows five rows with Show all.',
       ]},
      {'heading': 'AI Researcher, AI Competitor and ASO Score Simulator (Pro)',
       'intro': [],
       'items': [
           ('Results open on <strong>What we found</strong>: how many keywords to target now, to climb '
            'or to skip, the best five, and a suggested listing. The AI Competitor shows what you can '
            'win from that app, with its rank on each keyword.'),
           ('<strong>Suggested Metadata</strong> is three cards: your new listing with its keyword '
            'field and copy buttons, then the title and subtitle choices to pick from.'),
           '<strong>Simulate this metadata</strong> opens the Simulator filled in, with a Back link.',
           ('The Simulator switches between <strong>Score my metadata</strong> and <strong>Localize my '
            'metadata</strong>, and AI Feedback is now <strong>AI notes</strong>.'),
           ('<strong>Copy as text</strong> and <strong>Save as Markdown</strong> are in each result\'s '
            '⋯ menu, and tables in the AI\'s write-up show as tables.'),
           'Without Pro, each tool shows a preview of its results with sample data.',
       ]},
      {'heading': 'The Mac app',
       'intro': [],
       'items': [
           ('Closing the window keeps RespectASO running in the menu bar, so the daily update and '
            'Rival Tracker keep going. The menu bar opens the window, updates all tracked keywords or '
            'quits.'),
           'RespectASO asks once whether to open when you log in; change it in Settings, Mac App.',
           'A missed daily update runs shortly after your Mac wakes.',
           ('<strong>Activity</strong> in the top bar shows what is running and what is up next, and '
            'lets you reorder, run next or remove a task.'),
       ]},
      {'heading': 'Fixed',
       'intro': [],
       'items': [
           ('A brief App Store hiccup no longer stops an AI Competitor run with "not found", and a '
            'failed run says whether Apple, the link or the AI service is the cause.'),
           ('An AI run no longer fails when Apple slows down mid-run, and when the AI service does '
            'not answer, the run says to try again in a few minutes.'),
           'Long answers from Anthropic models are no longer cut off.',
           ('Refreshing an app on the Apps page says whether Apple has no listing for it or did not '
            'answer.'),
       ]},
  ]},
 {'version': '2.28.1',
  'date': '2026-09-27',
  'title': 'The AI Competitor runs again, and the AI tabs say whose chances they score',
  'kind': 'patch',
  'sections': [
      {'heading': 'Fixed',
       'items': [
           ('<strong>Every AI Competitor analysis stopped at its second keyword</strong> with '
            '"RespectASO ran into a problem of its own". It runs to the end again, for a new '
            'app and for your own app.'),
       ]},
      {'heading': 'A clearer choice of whose chances to score',
       'items': [
           ('The AI Researcher and AI Competitor forms offer two choices: <strong>A new '
            'app</strong> shows what any app starting from zero can win, and <strong>My '
            'app</strong> uses your app\'s ratings and the ranks your Dashboard measured. The '
            'choice does not change how keywords are found, only their scores and the '
            'keywords the AI recommends.'),
           ('Every run\'s header and its Overview say whose chances its scores show, with '
            'the app\'s ratings in that country.'),
           ('When your app is in another App Store category than the niche, the results say '
            'so, and the AI Competitor form warns before the run: the App Store ranks apps for '
            'keywords that match what they do, so the scores read too high there.'),
           'Every dropdown shows an arrow, so it looks like one.',
       ]},
      {'heading': 'The ASO Score Simulator says what to do next',
       'items': [
           ('The card under the score now ends on the next step. A first run points to both '
            'ways up: collecting ratings, and trying the versions in the Suggested Metadata '
            'tab. A refined version names the step it refines, as the Iteration Trail does, '
            'and reads its comparison with it: keep refining while versions gain; once one '
            'brings about the same, it says so, repeats what the version still brings over '
            'your current metadata, and names ratings as what moves the score from there.'),
       ]},
  ]},
 {'version': '2.28.0',
  'date': '2026-09-27',
  'title': 'A Simulator score that explains itself, AI tabs that score for your app, and honest download ranges',
  'kind': 'feature',
  'sections': [
      {'heading': 'The ASO Score Simulator explains its score',
       'intro': [('The score now says what your keywords can bring your app, and a card under it '
                  'says why it is where it is and how far it can go.')],
       'items': [
           ('When your app has few ratings, the card says so: what the same metadata would score '
            'with 100 ratings, and that collecting ratings is the next step.'),
           ('Every run shows its ceiling: what that version would score, and bring in, at #1 for '
            'every keyword it targets.'),
           ('Refined versions say how their search downloads compare with your current metadata '
            'and with the previous version, for example about twice as many.'),
           ('Every number uses your app\'s ratings as they are today, so older runs and new ones '
            'compare fairly.'),
           ('The AI compares keywords by the downloads they can bring your app, and says when a '
            'suggestion drops your app\'s name from the title.'),
           'Fixed: refining a simulation from an AI assistant through MCP stopped with an error.',
       ]},
      {'heading': 'The AI Researcher and AI Competitor score keywords for your app',
       'intro': [('Pick one of your apps under the country, and every keyword is scored for it, '
                  'from its ratings and the ranks your Dashboard measured. Keep "A brand new app" '
                  'to size up a niche you are not in yet.')],
       'items': [
           'History cards name the app a run was scored for.',
           'The MCP tools can score for your app too.',
       ]},
      {'heading': 'Download figures are honest ranges',
       'intro': [('Every download figure is now a range, from a tenth of the estimate up to the '
                  'estimate. Real downloads depend on how many people search a term and on how '
                  'many of the people who see your app install it, which no tool can measure. '
                  'App Store Connect shows your real figures.')],
       'items': [
           ('The Dashboard, keyword tables and charts, the Opportunity Finder, the AI tabs and '
            'exports all show the same range.'),
           ('For terms Apple does not report, search volumes read "up to", because the real '
            'volume can be far lower.'),
           'Opportunity scores and keyword tags stay as they were.',
       ]},
      {'heading': 'Smaller improvements',
       'intro': [],
       'items': [
           ('A wrong address or an unexpected error now shows a RespectASO page with a way back, '
            'instead of a technical error page.'),
           'Opening a run that was deleted says so in plain words.',
           ('The version comparison treats a word and its plural as one word, as the App Store '
            'does.'),
           'The progress strip at the bottom of the page no longer covers the footer.',
       ]},
  ]},
 {'version': '2.27.0',
  'date': '2026-09-23',
  'title': 'Every App Store country, an Opportunity score you can act on, and 3-month licenses',
  'kind': 'feature',
  'sections': [
      {'heading': 'Every App Store country',
       'intro': [('RespectASO now covers all 175 App Store storefronts, up from 30. Israel, '
                  'the Balkans, the Baltics, most of Latin America and Africa, and the rest '
                  'of Asia can be picked in keyword search, the Opportunity Finder and the '
                  'AI tabs.')],
       'items': [
           ('Type a country\'s name to find it, or pick a whole region or a preset such as '
            'the Top 10 markets.'),
           ('The country list marks where Apple publishes no search popularity, so you know '
            'the score there is RespectASO\'s estimate, and where Apple offers no App Store '
            'language for your listing. The AI tabs tell you too.'),
           ('Download estimates use each country\'s own market size. When a keyword gets '
            'under one search a day in a small market, RespectASO says so instead of showing '
            'zeros.'),
           'The Methodology page lists every storefront and what data exists there.',
           'Your saved keywords and their history are untouched.',
       ]},
      {'heading': 'The Opportunity Finder runs in the background',
       'intro': [('Pick the countries you want to compare, and the button tells you how long '
                  'the scan will take before you start it.')],
       'items': [
           ('Leave the page, or quit RespectASO, while it runs: the scan picks up where it '
            'left off. Pause it, resume it or stop it, and the countries already scanned are '
            'kept.'),
           ('Results appear as each country finishes, and a strip at the bottom of every page '
            'shows how far along it is.'),
           'A country that fails can be scanned again on its own.',
           ('Fixed: the advice on an expanded row read the same whatever the data said, and '
            'rows saved to Search History from this tab lost their category.'),
       ]},
      {'heading': 'Opportunity: one number you can act on',
       'intro': [('Opportunity now tells you what a keyword is worth in downloads, in that '
                  'country, at the rank an app like yours can realistically reach. 50 means '
                  'about one download a day, and higher is better.')],
       'items': [
           ('The score is for a real app: yours when the keyword is tracked for one of your '
            'apps, judged by its ratings, stars and age in that country, or a brand new app '
            'when it is not. Every table says above the column whose score it shows, and '
            'where your app already ranks for a keyword, its real rank is used.'),
           ('Hover a score to see why: how strong the apps already ranking are, and what that '
            'means in downloads.'),
           ('The Downloads at #1 column shows what the top spot is worth, so a keyword that '
            'brings little today but a lot at #1 is easy to spot.'),
           ('Scores change smoothly as a keyword gets harder or a market gets smaller, with no '
            'sudden drops, and the same keyword never scores lower in a bigger market.'),
           ('Expect lower scores for a brand new app than before. New apps usually land further '
            'down the results, and the score is now honest about that. Easy keywords that people '
            'really search for are where a new app wins.'),
           ('Your saved keywords are scored again automatically the first time you open this '
            'version.'),
       ]},
      {'heading': 'Five clear tags',
       'intro': [('Every keyword gets one of five tags, and a tag never contradicts the numbers '
                  'beside it. Hover a tag to see what it means for that row.')],
       'items': [
           ('<strong>Sweet Spot</strong>, <strong>Good Target</strong> and '
            '<strong>Supporting</strong> say what a keyword brings the app today: about ten '
            'downloads a day or more, about one a day or more, and less than that.'),
           ('<strong>Worth Climbing</strong>: little today, but a download a day or more if you '
            'reach #1.'),
           '<strong>Low Volume</strong>: even #1 would bring less than one download a day.',
           ('Hidden Gem, Avoid and Moderate are gone, and your saved keywords are tagged again '
            'under the new rules.'),
       ]},
      {'heading': 'AI tabs you can read at a glance, and AI runs you can trust',
       'items': [
           ('The AI Researcher, AI Competitor and ASO Simulator tables use the same Opportunity '
            'score and tags as the Dashboard, explain every column on hover, and use the full '
            'width of the window. Past runs are shown under the current scoring.'),
           ('The AI sees what a keyword is worth today and at #1, so its advice for a new app '
            'is more useful.'),
           ('When an AI run fails, its card says what went wrong, whose side the problem is on '
            'and what to do next, with a Copy button for a report that leaves out your keys.'),
           ('Runs on OpenAI models through OpenRouter no longer fail at the last step, and a '
            'wrong key or model ID stops a run in seconds instead of minutes.'),
           ('Test model in Settings now checks a model the way a real run uses it, so a model '
            'that passes the test works in practice.'),
           'Validate works again for Gemini keys, and says why a key was refused.',
       ]},
      {'heading': 'Licenses for 3 months or 12 months',
       'items': [
           ('A Pro license is now sold for 3 months or 12 months, one payment either way, and '
            'nothing renews by itself.'),
           ('Buying again with the same email adds the new period after your current one ends, '
            'so buying early never costs you days.'),
           ('The expiry reminder comes 30 days before a 12-month license ends, and 10 days '
            'before a 3-month one.'),
           'The invite programme has ended. Months already added to a license stay on it.',
       ]},
      {'heading': 'Smaller improvements',
       'items': [
           ('Filtering, sorting and paging on the Dashboard, Top Search Terms and Apps update the '
            'list where you are, instead of reloading the page and jumping back to the top. The '
            'search box filters as you type.'),
           ('Close on finished search results now clears them for good. It used to bring back '
            'the previous search, one press per past search.'),
           ('A tooltip always describes the row under your mouse, even in a filtered list, and '
            'names its keyword.'),
           'Source badges are spelled out: Title + Keyword Field instead of Title + KF.',
           'The Methodology page explains what the numbers mean in plain words.',
           'Without a Pro license, a Go Pro button under the navigation shows what Pro adds.',
       ]},
  ]},
 {'version': '2.25.0',
  'date': '2026-09-05',
  'title': 'Research up to 1,000 keywords in one search',
  'kind': 'feature',
  'sections': [
      {'heading': 'Paste a whole keyword list and get on with your day',
       'intro': [('The Keyword Research tab now takes up to 1,000 keywords per search with '
                  'Pro (3 per search in the free version) and does the work in the '
                  'background.')],
       'items': [
           ('<strong>Switch tabs freely.</strong> A search keeps going while you use the rest '
            'of RespectASO, and its results stream into your Search History as they come in. '
            'A small strip at the bottom of every other page shows how far it is.'),
           ('<strong>Quit and it continues.</strong> Close RespectASO in the middle of a long '
            'search and it picks up where it left off the next time you open the app - the '
            'same after a crash or a restart.'),
           ('<strong>Pause and resume.</strong> Pause a search at any point; everything '
            'researched so far is already in your Search History. Resume when you like, copy '
            'the remaining keywords, or discard the rest. Nothing is ever thrown away without '
            'asking you first.'),
           ('<strong>A quick check while a long search runs.</strong> Need one keyword now? '
            'Search it and press Run now: the long search steps aside for a moment and '
            'resumes by itself right after.'),
           ('<strong>Reorder the queue.</strong> Keyword searches and AI runs line up in one '
            'queue you can see from every tab. Move a run up or down, put it next, or start '
            'it now.'),
           ('<strong>Nothing is silently dropped.</strong> A keyword Apple would not answer '
            'for is listed at the end of the search with a one-click "Search these again". '
            'Over the limit? The search tells you the count instead of quietly cutting the '
            'list.'),
       ]},
      {'heading': 'Keep your daily refresh short',
       'items': [
           ('Once the daily ranking refresh of your tracked keywords takes an hour or more, '
            'the dashboard says so and shows the Low Volume and Avoid keywords you could '
            'drop, with a one-click filter to review and delete them.'),
       ]},
      {'heading': 'Quality of life',
       'items': [
           ('The keyword field takes one keyword per line as well as comma-separated lists, '
            'grows as you paste, and counts the keywords as you type.'),
           ('The Search History header says when rankings were last refreshed and reminds '
            'you that they refresh once a day while RespectASO is open.'),
           ('The "+ Track" button on Top Search Terms scores the keyword right away, even '
            'while a long search is running.'),
           ('The "Unable to check for updates" note no longer appears in the top corner '
            'after a busy session.'),
       ]},
      {'heading': 'See Top Search Terms before you unlock it',
       'items': [
           ('Without a Pro license, or before Apple Ads is connected, the Top Search Terms '
            'tab now shows the real page filled with sample data, the search terms locked, '
            'and the one step that unlocks it: get or renew a license, activate a key, '
            'connect Apple Ads, or wait for the first weekly sync.'),
       ]},
      {'heading': 'Fixed',
       'items': [
           ('<strong>Run-together title spellings count.</strong> An app called "ScrollLess" '
            'now counts as using "scroll less" in its title, so the "apps use this keyword '
            'in their title" figure matches the list you see, and the keyword is '
            'highlighted as one chip instead of two.'),
           ('The tier cards, insights and signals say "ratings", the column they are read '
            'against, instead of "reviews".'),
           ('A stray line of template text no longer appears above the AI button in the '
            "dashboard's App Summary."),
       ]},
  ]},
 {'version': '2.24.1',
  'date': '2026-08-25',
  'title': 'The Invite a friend panel and license renewal reach respectaso.com again',
  'kind': 'patch',
  'sections': [{'heading': 'Fixed',
                'items': [('<strong>"Couldn\'t reach respectaso.com" in the Invite a friend '
                           'panel.</strong> The panel showed this even with a working '
                           'connection. It loads again.'),
                          ('<strong>Renewed and extended licenses are picked up again.</strong> '
                           'The same problem kept a renewal from arriving automatically or '
                           'through "Check for renewed license". Both work again.')]}]},
 {'version': '2.24.0',
  'date': '2026-08-25',
  'title': 'Invite a friend, queue your AI runs, use any AI service',
  'kind': 'feature',
  'sections': [
      {'heading': 'Invite a friend, and both of you get 3 months',
       'intro': [('Settings \u2192 License has a new Invite a friend panel. Generate a code, '
                  'send it to someone who does ASO, and when they buy Pro your license '
                  'grows by three months.')],
       'items': [
           ('<strong>Three months per friend, with no limit.</strong> Every friend who buys '
            'Pro with one of your codes adds three months to your license. Invite as many '
            'people as you like.'),
           ('<strong>Your friend gets 15 months instead of 12.</strong> A first RespectASO '
            'Pro license bought with an invite code runs fifteen months for the price of '
            'twelve.'),
           ('<strong>Codes work once and last 90 days.</strong> Generate up to five at a '
            'time, copy a code or a ready-made message with one click, and see at a glance '
            'which ones have been used.'),
       ]},
      {'heading': 'Line up as many runs as you like',
       'intro': [('The input form no longer disappears while a run is in progress. Start '
                  'another one and it waits its turn, so you can set up a whole afternoon '
                  'of research in a couple of minutes and come back to the results.')],
       'items': [
           ('<strong>Add to Queue.</strong> While something is running, the button on every '
            'AI tab reads "Add to Queue" - fill in the form, submit, tweak a country or a '
            'title, submit again.'),
           ('<strong>One run at a time.</strong> Runs from the AI Niche Researcher, the AI '
            'Competitor Analyzer and the ASO Score Simulator all share one queue and run in '
            "the order you started them, so two analyses never get in each other's way."),
           ('<strong>See and change what is up next.</strong> Every AI tab shows the run '
            'that is executing (and which tab it belongs to) plus everything waiting behind '
            'it. Remove a single run, or clear the queue, from wherever you happen to be.'),
           ('<strong>Results find you.</strong> If you are still on the tab when a run '
            'finishes, its results open as before. If you moved on to something else, a '
            'short notice tells you it finished and takes you straight to it.'),
       ]},
      {'heading': 'Retry a failed run with one click',
       'items': [
           ('<strong>Same inputs, one click.</strong> A failed or cancelled run on any AI '
            'tab can be retried without re-typing the title, subtitle, keywords, country '
            'or language. Failed and cancelled runs in your history get a Retry button too.'),
           ('<strong>One card, not two.</strong> A retried run updates its card in place - '
            'in queue, running, then done - instead of leaving the failed card next to a '
            'new one.'),
           ('A retry uses your current AI settings, so switching provider or model and '
            'clicking Retry is the way to try again with a different model.'),
       ]},
      {'heading': 'Connect any OpenAI-compatible AI service',
       'intro': [('Settings \u2192 AI has a new Custom endpoint option next to the existing '
                  'providers.')],
       'items': [
           ("<strong>Base URL, API key, model ID.</strong> Enter the service's Base URL, "
            'your key and a model ID, run the built-in compatibility test once, and it is '
            'active. Works with OpenCode Zen, Groq, a LiteLLM proxy or any other service '
            'that speaks the OpenAI API.'),
           ('Your requests go only to the service whose Base URL you entered, and your key '
            'stays on your computer - RespectASO never sees it.'),
       ]},
      {'heading': 'Nothing gets stuck any more',
       'items': [
           ('A run that was in progress when you closed RespectASO now shows up as failed '
            'with a Retry button, instead of looking like it is still running forever. '
            'Anything that was waiting in the queue picks up again when you reopen the app.'),
           ('The run timer counts only the time a run was actually working, not the time it '
            'spent waiting for its turn.'),
       ]},
      {'heading': 'Quality of life',
       'items': [
           'Your license extension arrives automatically - there is no key to paste.',
           ('The Respectlytics banner no longer shows while you have an active Pro '
            'license, and without one you can hide it with one click.'),
       ]},
  ]},
 {'version': '2.22.0',
  'date': '2026-08-19',
  'title': "Apple's official search data, a smarter estimate, and Top Search Terms",
  'kind': 'feature',
  'sections': [
      {'heading': "Apple's search data, now through Apple's official API",
       'intro': [("The Apple Ads popularity source has been rebuilt on Apple's new official "
                  'Apple Ads Platform API. The sign-in window is gone: connecting is a '
                  'one-time, five-minute API key setup - no campaigns, no spend, no payment '
                  'method - and your key stays on your computer.')],
       'items': [
           ("<strong>Official weekly data.</strong> RespectASO syncs Apple's official top "
            'search terms per storefront and category every week, automatically. Keywords '
            "Apple reports get Apple's own 1–100 value; the rest are covered by the "
            'estimate, clearly labeled.'),
           ('<strong>Works everywhere.</strong> The Apple source now works in the desktop '
            'app, the browser edition, and Docker - it was native-Mac-only before.'),
           ('<strong>Faster scoring.</strong> Scans and analyses no longer wait on Apple '
            'for popularity.'),
       ]},
      {'heading': 'Top Search Terms - a new Pro tab',
       'intro': [("Browse what people actually search on the App Store: Apple's official "
                  'most-searched terms per storefront and category, with rank, popularity, '
                  "and Apple's 1–5 tier.")],
       'items': [
           'See the weekly climbers, fallers, and brand-new terms at a glance.',
           "Follow any term's week-by-week history with sparklines and a full chart.",
           ('Track any term for the app you choose, or send it straight to the AI '
            'Researcher - one click each.'),
           ("If you run Apple Ads campaigns, your ads' impression share per search "
            "term appears on the dashboard."),
       ]},
      {'heading': 'A smarter, measured estimate',
       'intro': [('The built-in popularity estimate has been recalibrated against hundreds '
                  "of Apple's official values, so both sources now speak the same 1–100 "
                  'scale and popular brand keywords are recognized far more reliably. Your '
                  'keyword history is re-scored automatically so everything stays '
                  'comparable - expect the numbers to shift once, by design. Every '
                  'popularity badge now explains itself on hover: which source produced the '
                  'number, and exactly how it was derived.')],
       'items': []},
      {'heading': 'Use any AI model, from any provider',
       'intro': [('OpenAI, Anthropic, and Google Gemini now work like OpenRouter already '
                  'did: type any model ID the provider offers, run the built-in test, and '
                  "it's ready - new models work the day they ship, no app update needed. "
                  'A new AI response deadline (Settings, default 60 minutes) stops a '
                  'stalled model from eating your afternoon, and the progress view now '
                  'shows elapsed time and warns when a model is responding unusually '
                  'slowly.')],
       'items': []},
      {'heading': 'Quality of life',
       'items': [
           ("This What's New page - the full release history, always available from the "
            'version badge in the footer and under Settings.'),
           ('Weekly Apple trend arrows on your keywords, plus an Apple popularity trend '
            'column in CSV exports.'),
           ('Top Search Terms remembers your storefront and category between visits, and '
            'warns you when you are viewing an earlier week.'),
           ('Settings: the Save button moved to the top, every unsaved change shows a '
            'clear warning, and a passed model test tells you when Save is still needed.'),
           ('MCP grows to 23 tools (top search terms and impression share are new), and '
            'the setup instructions for VS Code, ChatGPT Desktop, Claude Code, and Codex '
            'CLI were corrected and expanded.'),
           ('The Apple Ads connection wizard has a Start over button, so a mis-click no '
            'longer locks you on step 2.'),
       ]},
      {'heading': 'Fixes',
       'items': [
           'Saving AI settings no longer resets your Apple Ads connection.',
           'The Apple Ads setup guide page could fail to open - fixed.',
           'Tracked keywords are now marked the same way everywhere on Top Search Terms.',
       ]},
      {'heading': 'For existing Apple Ads users',
       'intro': [('Because the old sign-in mechanism no longer exists, the app will ask '
                  'you to reconnect once using the new key setup - about five minutes, '
                  'guided step by step. Your Apple data stays in use until the new '
                  'connection takes over.')],
       'items': []},
  ]},
 {'version': '2.21.1',
  'date': '2026-07-23',
  'title': 'Choose your keyword popularity source: Apple Ads or the RespectASO estimate',
  'kind': 'feature',
  'sections': [{'heading': 'Choose your keyword popularity source: Apple Ads or the RespectASO '
                           'estimate',
                'intro': [("You can now power all your scores with <strong>Apple's own search "
                           'popularity</strong>, fetched directly from your Apple Ads account, '
                           "as an alternative to RespectASO's built-in estimate. Sign in once "
                           "from Settings, and every keyword you track gets Apple's granular "
                           'popularity number next to the RespectASO estimate.')],
                'items': [('<strong>You decide which source drives your scores.</strong> '
                           'Popularity, opportunity, classifications, and download estimates '
                           'all follow your selection, and switching is one click and fully '
                           'reversible, including your full history and trends.'),
                          ('<strong>Both values, always visible.</strong> Wherever popularity '
                           'appears, a small badge shows which source produced it, with the '
                           "other source's value right beside it. Nothing hidden, nothing to "
                           'hover for.'),
                          ('<strong>New keywords get their Apple value instantly</strong>, the '
                           'moment they are scored.'),
                          ('<strong>Automatic, visible fallback.</strong> When Apple has no '
                           'value for a keyword, the estimate steps in and is clearly marked, '
                           'so your scores never go missing.'),
                          ('<strong>Free for everyone</strong>, with a built-in step-by-step '
                           'setup guide. No campaigns or ad spend required.')]},
               {'heading': 'Smarter, more honest AI analyses',
                'items': [('Every AI report now states which popularity source it used, both in '
                           'the report and in your saved-runs list.'),
                          ('When Apple reports its minimum value for many of your keywords, the '
                           'Simulator now explains what that means for your score and shows '
                           'what the same metadata would rate under the estimate, so a low '
                           'number never sends you in the wrong direction.'),
                          ('Score verdicts now describe what was measured, and the Simulator is '
                           'explicit that the readiness score measures search traffic '
                           'potential, not how well your metadata converts.')]},
               {'heading': 'MCP: your AI assistant gets more capable',
                'intro': [('The MCP server, part of RespectASO Pro, now includes tools to check '
                           'and switch your popularity source from Claude, Cursor, or any MCP '
                           'assistant, 21 tools in total. App references now accept the App '
                           'Store ID too, and we fixed an issue where some assistants could not '
                           'pass app ids at all.')]},
               {'heading': 'Also in this release',
                'items': [('The update banner now stays visible until you actually update, so '
                           "new versions can't slip by unnoticed."),
                          ('CSV exports now include both popularity values and the source per '
                           'keyword. The existing Popularity column follows your selected '
                           'source.')]}]},
 {'version': '2.20.0',
  'date': '2026-07-18',
  'title': 'License renewals now activate themselves',
  'kind': 'feature',
  'sections': [{'heading': 'Highlights',
                'items': [('<strong>License renewals now activate themselves.</strong> Renew '
                           'your Pro license on respectaso.com, open the app, and Pro is active '
                           'again - no need to find the email or paste a new key. If the app is '
                           'already open, a new <strong>Check for renewed license</strong> '
                           'button on Settings -&gt; License fetches your renewal on the '
                           'spot.')]},
               {'heading': 'Quality of Life',
                'items': [('Pasting a license key now gives clear, specific feedback: the app '
                           "tells you if you pasted the key that's already installed, and "
                           'expired keys show their exact expiry date along with where to find '
                           'your new one.'),
                          ('The license page now explains that renewals come with a new key, so '
                           "there's no more guessing why the old one stopped working.")]}]},
 {'version': '2.19.0',
  'date': '2026-07-15',
  'title': 'Keyword multi-select with bulk actions',
  'kind': 'feature',
  'sections': [{'heading': 'Highlights',
                'items': [('<strong>Work with many keywords at once.</strong> You can now '
                           'select multiple keywords on the Dashboard using checkboxes — and '
                           'your selection is remembered as you move between pages. Gather '
                           'keywords from anywhere in your list, then delete them or copy them '
                           'to your clipboard in a single action.')]},
               {'heading': 'Fixes',
                'items': [('<strong>The app always loads fully styled.</strong> Some users saw '
                           'a plain, unstyled page instead of the normal dark interface — '
                           'especially without an internet connection (#13). It now looks '
                           'right every time, online or offline.')]},
               {'heading': 'Quality of Life',
                'items': [('The App and Countries selectors on the Dashboard now line up '
                           'cleanly.')]}]},
 {'version': '2.18.0',
  'date': '2026-07-12',
  'title': 'Use the AI model you want - DeepSeek, free models, and hundreds more',
  'kind': 'feature',
  'sections': [{'heading': 'Use the AI model you want - DeepSeek, free models, and hundreds '
                           'more',
                'intro': [('RespectASO now connects to <strong>OpenRouter</strong>, giving you '
                           'access to practically any AI model on the market with a single key '
                           '- DeepSeek, Qwen, Llama, and hundreds of others, <strong>including '
                           'models that are completely free to use</strong>. Pick the model '
                           'that fits your budget and quality bar, and run the AI Researcher, '
                           'AI Competitor, and ASO Simulator on it.')]},
               {'heading': 'Highlights',
                'items': [('<strong>OpenRouter support.</strong> Add your OpenRouter key in '
                           'Settings → AI, type in any model from their catalog, and click '
                           '<strong>Test model</strong>. The built-in check confirms the model '
                           "handles RespectASO's analyses before you commit to a full run - "
                           "once it passes, you're ready to go."),
                          ('<strong>Choose your keyword lengths.</strong> All three AI tabs '
                           '(and the MCP tools) now let you pick which keyword lengths to work '
                           'with - 1, 2, 3, and now also 4 words. Hunting for long-tail '
                           'phrases? Uncheck the short lengths and the full research effort '
                           'goes into multi-word keywords instead.'),
                          ('<strong>Copy keywords straight from the dashboard.</strong> Every '
                           'keyword in your Search History now has a one-click copy button, and '
                           'you can show up to <strong>200 keywords per page</strong> - so your '
                           'whole list fits on one screen. Your page-size choice is remembered. '
                           'For grabbing everything at once, the CSV export is still there.')]},
               {'heading': 'Quality of Life',
                'items': [('The <strong>ASO Simulator</strong> now proposes <strong>up to 3 '
                           'alternative titles and subtitles</strong>, ordered best-first, each '
                           'explaining which keyword opportunity it targets - and if your '
                           'current metadata is already strong, it tells you to keep it rather '
                           'than change for the sake of change.'),
                          ('<strong>Apply Suggestions &amp; Re-Simulate</strong> keeps your '
                           'keyword-length selection, so before/after scores always compare '
                           'like with like.'),
                          ('Each analysis now shows <strong>which keyword lengths it '
                           'used</strong>, in the results and in your session history - and the '
                           'tabs explain why the words already in your title and subtitle are '
                           'always scored, whatever lengths you select.'),
                          ('The AI provider list in Settings has a <strong>cleaner '
                           "layout</strong> that's easier to scan now that there are five "
                           'providers to choose from.')]},
               {'heading': 'Fixed',
                'intro': [('Thanks to <strong>@gerasimoph</strong> and '
                           '<strong>@foxfortmobile</strong> - both of the headline improvements '
                           'in this release started as your requests (#11, #12).')],
                'items': [('A successful OpenRouter model test now takes effect immediately - '
                           'previously you also had to click Save Settings, which was easy to '
                           'miss.'),
                          'Flipping dashboard pages no longer drops an active keyword search.',
                          ('The AI tabs no longer show rough per-run dollar estimates - with so '
                           'many models to choose from, they could mislead. The actual token '
                           'usage after each run remains your reliable cost signal.')]}]},
 {'version': '2.17.1',
  'date': '2026-07-03',
  'title': 'Opportunity Search is working again',
  'kind': 'patch',
  'sections': [{'heading': 'Opportunity Search is working again',
                'intro': [('This release fixes a bug that made the <strong>Opportunity '
                           'Search</strong> tool unusable when you drive RespectASO from an MCP '
                           'client such as Claude Desktop. Every call failed with an internal '
                           'error, no matter which keyword you tried. It now runs correctly, '
                           'scanning opportunities across all supported countries as '
                           'intended.')]},
               {'heading': 'Fixed',
                'intro': [('Thanks to <strong>@imtomdev</strong> for the clear bug report that '
                           'made this quick to pin down.')],
                'items': [('<strong>Opportunity Search (MCP) restored.</strong> The '
                           '<code>opportunity_search</code> tool no longer errors out on every '
                           'call - multi-country opportunity scans work again.')]}]},
 {'version': '2.17.0',
  'date': '2026-06-07',
  'title': 'Run AI on your own Mac — introducing Local AI (Beta)',
  'kind': 'feature',
  'sections': [{'heading': 'Run AI on your own Mac — introducing Local AI (Beta)',
                'intro': [('RespectASO now works with <strong>local AI models running right on '
                           'your own machine</strong> — through Ollama, LM Studio, or any '
                           'compatible local server. Point RespectASO at your local model and '
                           'the AI Researcher, AI Competitor, and ASO Simulator run entirely on '
                           'your own hardware, with no cloud API costs.')]},
               {'heading': 'Highlights',
                'items': [('<strong>Bring your own model.</strong> Connect Ollama or LM Studio '
                           "in Settings → AI, choose your model, and you're ready. A one‑click "
                           '<strong>Detect</strong> finds the models you already have '
                           'installed.'),
                          ('<strong>Check before you commit.</strong> A built‑in <strong>Test '
                           'Local AI</strong> runs a quick, representative check so you know '
                           'your setup is ready before you start a full analysis.'),
                          ('<strong>See it working.</strong> Every AI tab now shows live '
                           'progress while your model thinks — how much it has written and how '
                           'fast — so a longer run never feels stuck.'),
                          ('<strong>Stop means stop.</strong> Cancelling an analysis now halts '
                           'the work right away and frees your machine.'),
                          ('<strong>Clearer guidance.</strong> Friendlier, more helpful '
                           'messages when something needs your attention, with practical next '
                           'steps instead of cryptic errors.')]},
               {'heading': 'Good to know',
                'intro': [('Local AI is labelled <strong>Beta</strong> while we keep refining '
                           'it across the wide range of local models out there.')],
                'items': [("RespectASO's analyses involve <strong>demanding "
                           "processing</strong>, and local AI models <strong>won't perform "
                           'equally well on every device</strong> — how smoothly things run '
                           "depends on your Mac's hardware."),
                          ("<strong>Bigger models handle RespectASO's multi‑step workflows far "
                           'better</strong>, returning more robust and more relevant '
                           'suggestions. If a smaller model feels slow or its results feel '
                           'thin, a larger one is well worth it.'),
                          ('Prefer the cloud? Your existing OpenAI, Anthropic, and Gemini '
                           'options are unchanged — Local AI is simply a new, cost‑free '
                           'choice.')]}]},
 {'version': '2.16.0',
  'date': '2026-06-03',
  'title': 'Sharper keyword suggestions across every AI tab',
  'kind': 'feature',
  'sections': [{'heading': 'Highlights',
                'items': [('<strong>Sharper keyword suggestions across every AI tab.</strong> '
                           'The Score Simulator, Niche Researcher, and Competitor Analyzer now '
                           'suggest keywords that genuinely fit your app — every word earns its '
                           'place instead of padding the list.'),
                          ('<strong>Your keyword field is held to a higher standard.</strong> '
                           "It's now judged for relevance just like your title and subtitle, so "
                           'the keywords you copy into App Store Connect actually match what '
                           'your app does — better for ranking <em>and</em> conversion.'),
                          ('<strong>No more wasted keyword space.</strong> Suggestions no '
                           'longer include both a word and its plural (like "hour" and "hours") '
                           '— that freed-up space goes to keywords that broaden your reach.'),
                          ('<strong>Long-tail phrases that people actually search.</strong> '
                           'Awkward, nonsensical keyword combinations are gone. You get more '
                           'real, natural search phrases to choose from — and far less noise to '
                           'sift through.')]}]},
 {'version': '2.15.1',
  'date': '2026-06-02',
  'title': 'Smoother, more reliable AI. Setting up your AI provider is now simpler and more '
           'dependable…',
  'kind': 'patch',
  'sections': [{'heading': 'Highlights',
                'intro': [('<strong>Smoother, more reliable AI.</strong> Setting up your AI '
                           'provider is now simpler and more dependable. The model list in '
                           'Settings shows a curated set of current, ready-to-use models — so '
                           'the AI Niche Researcher, AI Competitor Analyzer, and ASO Score '
                           'Simulator just work, across OpenAI, Anthropic, and Google Gemini.')]},
               {'heading': 'Quality of Life',
                'items': [('If a provider ever updates or retires one of its models, RespectASO '
                           'now keeps going automatically instead of stopping with an error — '
                           'your AI features stay available.'),
                          'Cleaner, more predictable choices when picking your AI model.']}]},
 {'version': '2.15.0',
  'date': '2026-06-02',
  'title': 'Keep your app details in sync with the App Store Renamed your app, refreshed its '
           'icon, or …',
  'kind': 'feature',
  'sections': [{'heading': 'Highlights',
                'intro': [('<strong>Keep your app details in sync with the App Store</strong> '
                           'Renamed your app, refreshed its icon, or updated your developer '
                           'name? Open the <strong>Apps</strong> tab and click the new refresh '
                           'button beside any app — RespectASO pulls the current title, icon, '
                           'and developer name straight from the App Store, so the right '
                           'details follow you everywhere you work.'),
                          ('<strong>Always the latest AI models</strong> The model picker in '
                           '<strong>AI Settings</strong> now keeps itself current. When your AI '
                           'provider ships a newer model, it shows up automatically — no app '
                           "update required. And if a model you'd chosen is ever retired, "
                           'RespectASO moves you to a current one, so AI Researcher, '
                           'Competitor analysis, and the Simulator keep running without a '
                           'hitch.'),
                          '---',
                          ('<strong>Requires:</strong> macOS on Apple Silicon (M1 or '
                           'later).')]}]},
 {'version': '2.14.0',
  'date': '2026-05-21',
  'title': 'See your whole ASO picture at a glance',
  'kind': 'feature',
  'sections': [{'heading': 'See your whole ASO picture at a glance',
                'intro': [('The Dashboard now opens with a brand-new <strong>App '
                           'Summary</strong> — an instant, at-a-glance read on how your app is '
                           'really doing for the keywords you track.'),
                          "For each app you'll see:",
                          ("It's collapsible whenever you want more room, and it stays in sync "
                           'automatically as you add keywords or refresh your rankings.')],
                'items': [('<strong>Daily downloads now</strong> and your <strong>growth '
                           'potential</strong> if you reached the top spots'),
                          ('<strong>Where you rank</strong> and which keyword is driving the '
                           'most traffic'),
                          ('Your single <strong>biggest opportunity</strong> — the keyword with '
                           'the most untapped upside'),
                          ('A clear breakdown <strong>by country</strong>, so multi-market apps '
                           'can spot exactly where to focus')]},
               {'heading': 'Bring keywords over, ready to act on',
                'intro': [('Keywords you add from the AI tools now land in your Dashboard fully '
                           'scored — complete with download estimates — so you can analyze and '
                           'prioritize them immediately.')]},
               {'heading': 'A clearer, smoother Dashboard',
                'intro': ['---',
                          ('<em>RespectASO runs on your Mac. No accounts and no API keys, and your '
                           'research is stored only on your Mac.</em>')],
                'items': [('Friendlier labels and helpful explanations throughout, so every '
                           'number is easy to understand'),
                          'Tidier hover details that appear right where you expect them',
                          ('A more intuitive flow when switching between apps and filtering '
                           'your keywords')]}]},
 {'version': '2.13.0',
  'date': '2026-05-11',
  'title': 'Compatibility',
  'kind': 'feature',
  'sections': [{'heading': "What's new",
                'intro': [('<strong>See when your rankings were last refreshed.</strong> A live '
                           '"Rankings auto-refreshed X ago" indicator now sits right under your '
                           'Search History heading — at a glance, you know whether the numbers '
                           "you're looking at are fresh.")]},
               {'heading': 'Compatibility', 'items': ['macOS 11 or later (unchanged).']}]},
 {'version': '2.12.0',
  'date': '2026-05-10',
  'title': 'Compatibility',
  'kind': 'feature',
  'sections': [{'heading': 'Highlights',
                'items': [('<strong>Title and subtitle suggestions stay true to what your app '
                           "actually does.</strong> The AI now treats relevance to your app's "
                           'core functionality as the first filter — a high-opportunity keyword '
                           "that doesn't describe your app gets rejected, even if it ranks at "
                           'the top of the opportunity table. You get titles users will tap on, '
                           'not just rank for.'),
                          ('<strong>Localized metadata reads as a real app name in every '
                           'supported language.</strong> Generating metadata for any of the 30 '
                           'supported App Store storefronts now produces something a native '
                           'speaker would actually write — proper prepositions, particles, '
                           'compounding, and word order — instead of a flat list of keywords '
                           'translated word-for-word from English. The same standard applies to '
                           'Spanish, French, German, Japanese, Korean, Chinese, Arabic, '
                           'Russian, Turkish and every other locale we ship.'),
                          ("<strong>Runs no longer get stuck when Apple's App Store slows "
                           'down.</strong> When Apple stays slow, a run now finishes with the '
                           'results it has and tells you to run it again in a few minutes, '
                           'instead of hanging on one keyword for minutes.')]},
               {'heading': 'Quality of Life',
                'items': [('<strong>Live status when things slow down.</strong> A banner in the '
                           "AI tab progress panel says when Apple's App Store is answering "
                           'slowly, and roughly how much longer to expect.'),
                          ('<strong>Cleaner non-English runs.</strong> When you target a '
                           'non-English App Store, the AI Simulator, Niche Researcher, and '
                           'Competitor Analyzer now stay strictly within the target language '
                           'end-to-end — keyword scoring no longer drifts into English near the '
                           'end of a run.'),
                          ("<strong>Clearer guidance when a run can't complete.</strong> If a "
                           "run had to stop early because Apple's App Store was too slow, the "
                           'result page now shows a clear amber banner above your readiness '
                           'score that says to run it again in a few minutes, so you know '
                           'whether the result is complete.')]},
               {'heading': 'Compatibility', 'items': ['macOS 11 or later (unchanged).']}]},
 {'version': '2.11.0',
  'date': '2026-05-08',
  'title': 'RespectASO v2.11.0',
  'kind': 'feature',
  'sections': [{'heading': 'RespectASO v2.11.0',
                'intro': [('Multi-language metadata — pick any App Store storefront, generate '
                           'native target-language versions.')]},
               {'heading': 'Highlights',
                'items': [('<strong>Suggestions language picker on AI Researcher, AI '
                           'Competitor, and ASO Score Simulator.</strong> Choose any of 30+ App '
                           'Store storefronts (English, French, German, Spanish, Japanese, '
                           'Korean, Chinese, Hindi, Arabic, Portuguese, and many more) and get '
                           'suggestions written natively for that market.'),
                          ('<strong>New Localize mode in ASO Score Simulator.</strong> Hand '
                           'over your existing metadata in any language and get a brand-new '
                           "title, subtitle, and keyword field in your target storefront's "
                           'language — native search phrases real local users actually type, '
                           'never machine translation.'),
                          ('<strong>Localize works across regional variants.</strong> Take your '
                           'en-US metadata to en-GB ("soccer" → "football"), es-ES to es-MX, '
                           'pt-BR to pt-PT, zh-Hans to zh-Hant, and more. The Simulator detects '
                           'when source and target match and offers a quick confirm-or-switch '
                           'prompt.'),
                          ('<strong>Bilingual output by design.</strong> Suggested titles, '
                           'subtitles, and keyword fields come back in your target language; AI '
                           'feedback and analysis stay in English so your decisions stay easy '
                           'to read.'),
                          ('<strong>Title pre-fill from the App Store.</strong> Pick your '
                           'tracked app and the App Title field auto-fills from the App '
                           'Store.')]},
               {'heading': 'Quality of Life',
                'items': [('<strong>Cleaner Simulator results.</strong> Title, subtitle, and '
                           'keyword field each get their own clearly-labelled row with a '
                           'one-click copy button — paste straight into App Store Connect.'),
                          ('<strong>Mode-aware results heading.</strong> Score mode says '
                           '"Evaluated Metadata"; Localize mode says "Generated [Language] '
                           'Metadata" so you always know what you\'re looking at.'),
                          ('<strong>"Source (your English)" sub-panel</strong> on Localize '
                           'results so you can compare side-by-side.'),
                          ('<strong>Refreshed locked AI Simulator preview</strong> matches the '
                           'real form pixel-for-pixel — no surprise after you activate Pro.')]}]},
 {'version': '2.10.2',
  'date': '2026-05-06',
  'title': 'See your download potential at a glance — every saved keyword in the dashboard now '
           'shows t…',
  'kind': 'patch',
  'sections': [{'heading': 'Highlights',
                'intro': [('<strong>See your download potential at a glance</strong> — every '
                           'saved keyword in the dashboard now shows the estimated daily '
                           "downloads you'd capture if you ranked #1, with a hover breakdown "
                           'across rank #1, #5, and #10. Sort the column to surface the '
                           'keywords with the biggest upside.')]}]},
 {'version': '2.10.1',
  'date': '2026-04-29',
  'title': 'RespectASO 2.10.1 — Save every term to Search History',
  'kind': 'patch',
  'sections': [{'heading': 'RespectASO 2.10.1 — Save every term to Search History',
                'intro': [('A small follow-up to 2.10.0 that closes a gap in the ASO Score '
                           "Simulator's Metadata Coverage Analysis.")]},
               {'heading': "What's fixed",
                'items': [('"Covered" terms whose source is a cross-field combination (for '
                           'example <em>KF + Title</em>, <em>Title Phrase</em>, <em>Keyword '
                           'Field Combo</em>) now consistently show the "track this term" '
                           'checkbox alongside every other term — so you can save them to '
                           'Search History with a single click.'),
                          ('These rows now carry the same complete score data as every other '
                           'tracked keyword, so once saved they appear in the Dashboard with '
                           'full popularity, difficulty, opportunity, and competitor '
                           'information.')]}]},
 {'version': '2.10.0',
  'date': '2026-04-29',
  'title': 'RespectASO 2.10.0 — Stronger metadata recommendations',
  'kind': 'feature',
  'sections': [{'heading': 'RespectASO 2.10.0 — Stronger metadata recommendations',
                'intro': [('This release draws metadata recommendations in the AI Niche '
                           'Researcher, AI Competitor Analyzer and ASO Score Simulator from a '
                           'much wider range of keywords.')]},
               {'heading': 'Highlights',
                'items': [('Recommendations are now built on a substantially larger and more '
                           'diverse pool of keyword candidates, surfacing stronger niche and '
                           'long-tail opportunities that earlier versions could overlook.'),
                          ('More consistent coverage across all three AI tools, so the quality '
                           'of suggestions no longer depends on which entry point you start '
                           'from.'),
                          ('Improved balance between high-volume head terms and natural '
                           'multi-word phrases, leading to more competitive title, subtitle, '
                           'and keyword field suggestions.')]},
               {'heading': 'Why it matters',
                'intro': [('A wider opportunity pool means each metadata suggestion is grounded '
                           'in more evidence — increasing the chance of finding the right fit '
                           "for your app's niche.")]}]},
 {'version': '2.9.1',
  'date': '2026-04-28',
  'title': 'Compatibility',
  'kind': 'patch',
  'sections': [{'heading': 'Highlights',
                'items': [('<strong>Improved metadata suggestion generation</strong> — title, '
                           'subtitle, and keyword-field recommendations across the AI tabs are '
                           'now better tuned to help your app capture more organic search '
                           'traffic.')]},
               {'heading': 'Compatibility',
                'items': ['macOS 11+ on Apple Silicon (M1 or later).']}]},
 {'version': '2.9.0',
  'date': '2026-04-27',
  'title': 'RespectASO v2.9.0',
  'kind': 'feature',
  'sections': [{'heading': 'RespectASO v2.9.0',
                'intro': [('A bigger, more polished AI workflow — and a smoother bridge from '
                           'your AI simulations into the Dashboard you already track keywords '
                           'with.')]},
               {'heading': 'Highlights'},
               {'heading': '🆕 Send AI Simulator keywords straight into your tracked Search '
                           'History',
                'intro': [('The ASO Simulator now lets you tick the keywords (and metadata '
                           "terms) that look most promising and add them to the Dashboard's "
                           'Search History for the same app, in one click. They arrive with '
                           'exactly the scores you just looked at, and keywords you already '
                           'track are skipped, so your rank history stays as it is.')]},
               {'heading': '📊 Live progress counter that survives tab switches',
                'intro': [('The "keywords scored" counter on AI Researcher, AI Competitor, and '
                           'ASO Simulator no longer resets to zero when you switch tabs and '
                           'come back. The number simply continues from where it was, in every '
                           'AI tab, every time.')]},
               {'heading': '📋 Copy and Export now work reliably in the native Mac app',
                'intro': [('The <strong>Copy</strong> button on every AI tab finally just works '
                           'in the native Mac app, and Copy and Export respond the moment you '
                           'click, with no silent failures.')]},
               {'heading': '💡 Honest "your description is limiting your suggestions" guidance',
                'intro': [('When ASO Simulator detects that your live App Store description is '
                           'shorter than what Apple allows (4,000 characters), it now shows a '
                           'clear amber notice explaining <em>why</em> the suggestions feel '
                           'safer than they could be — and gives you two concrete options to '
                           'get richer ideas, including a one-click jump to the Refine '
                           'tab.')]},
               {'heading': '🧭 Dashboard keyword table: rank column always visible',
                'intro': [("The Dashboard's keyword table now always shows the "
                           '<strong>Rank</strong> column, even when "All apps" is selected. '
                           'Keywords tied to a tracked app show your real rank; keywords '
                           'without an app show "—". You can scan rank performance across your '
                           'portfolio at a glance.')]},
               {'heading': '✨ Cleaner sticky result headers across all 3 AI tabs',
                'intro': [('The result headers on AI Researcher, AI Competitor, and ASO '
                           'Simulator have been reorganised into a calmer, more breathable '
                           'two-row layout. The badges (keywords analysed, chain total, elapsed '
                           'time) sit lightly under the title; the action buttons line up '
                           'neatly on the right.')]},
               {'heading': 'Quality of Life',
                'items': [('<strong>Dashboard layout fix</strong> — restored the spacing '
                           'between the Filters, Search, and Scoring Guide cards that was '
                           'visually cramped in the previous build.'),
                          ('<strong>Re-simulations stay instant</strong> — adding keywords from '
                           'a re-simulation into the Dashboard is just as instant as the '
                           'simulation itself.'),
                          ('<strong>Friendlier handling of older simulations</strong> — '
                           'simulations from earlier versions show a clear notice instead of a '
                           'broken state when you try to add their keywords to the Dashboard.')]},
               {'heading': 'Compatibility',
                'intro': [('Apple Silicon (M1 or later) macOS. Free edition still ships via '
                           'Docker; Pro AI features require the native .dmg and a Pro '
                           'license.')]}]},
 {'version': '2.8.0',
  'date': '2026-04-26',
  'title': 'RespectASO v2.8.0',
  'kind': 'feature',
  'sections': [{'heading': 'RespectASO v2.8.0'},
               {'heading': 'See your work happen in real time',
                'intro': ['AI features now show <strong>live progress</strong> while running:',
                          ('When the run finishes, the results header tells you exactly how '
                           'much work was done:'),
                          ('No more wondering whether the AI is still working or how thorough '
                           'the analysis was.')],
                'items': ['An elapsed-time clock ticking up',
                          'A live counter of how many keywords have been scored so far',
                          '<strong>X unique keywords analyzed</strong> in this run',
                          '<strong>How long it took</strong>',
                          ('For refinements: <strong>total unique keywords across all '
                           'iterations</strong> in the chain')]},
               {'heading': 'Sortable Opportunity column on the Dashboard',
                'intro': [('You can now sort your keyword history by '
                           '<strong>Opportunity</strong> — quickly surface your best targets. '
                           'Numeric columns (Popularity, Difficulty, Opportunity, Rank, '
                           'Competitors) now sort highest-first on the first click, which is '
                           'what you actually want.')]},
               {'heading': 'Get your app featured on the ASO Review Show',
                'intro': [('We added a Settings card linking to <strong>The Creator '
                           "Behind</strong>'s <a "
                           'href="https://www.youtube.com/playlist?list=PLvEPSrgsfJC2HeA1mFsAQ0nHtG1wPqOqG" '
                           'target="_blank" rel="noopener">ASO Review Show</a> — a YouTube '
                           "series that breaks down real apps' metadata using RespectASO. "
                           "Submit your app via the card and we'll consider featuring it in an "
                           'upcoming episode.')]},
               {'heading': 'Fixes',
                'intro': ['---',
                          ('<strong>Free vs Pro:</strong> All features above are available in '
                           'the free edition unless noted. The AI features (Researcher, '
                           'Competitor, Simulator) require a Pro license.'),
                          ('<strong>Compatibility:</strong> Apple Silicon Macs (M1 or later) '
                           'running macOS 11+. Internet required.'),
                          ('<strong>Upgrade:</strong> Download the new DMG, drag to '
                           'Applications. Your settings, license, and tracked apps carry over '
                           'automatically.')],
                'items': [('<strong>Settings:</strong> Changing the AI model (not just the '
                           'provider) now correctly shows the "unsaved changes" reminder.'),
                          ('<strong>External links</strong> in the native Mac app (email, web '
                           'links) now open reliably in your default browser or mail app.')]}]},
 {'version': '2.7.4',
  'date': '2026-04-17',
  'title': 'Complete AI Tab Exports',
  'kind': 'patch',
  'sections': [{'heading': "What's New"},
               {'heading': 'Complete AI Tab Exports',
                'intro': [('All three AI feature exports (Researcher, Competitor, Simulator) '
                           'now include the <strong>full report data</strong> — matching '
                           'exactly what you see in the app.'),
                          '<strong>Previously missing, now included:</strong>'],
                'items': ['<strong>Estimated downloads</strong> column in all keyword tables',
                          ('<strong>All metadata title/subtitle variants</strong> with '
                           'character counts, recommended badges, and overlap warnings'),
                          ('<strong>Metadata Coverage Analysis</strong> table with opportunity '
                           'scores and estimated downloads'),
                          '<strong>Token usage</strong> statistics (input/output/total)',
                          ('<strong>Simulator:</strong> ranking effectiveness score, readiness '
                           'warnings, ranking insights (download capture %, untapped keywords, '
                           'bonus rankings)'),
                          ('<strong>Competitor:</strong> full competitor profile (seller name, '
                           'version, release dates, current title/subtitle)'),
                          ('<strong>Researcher:</strong> keyword source column, "Research Next" '
                           'suggestions'),
                          ('<strong>No more keyword caps</strong> — all keywords are exported '
                           '(previously limited to 30)')]}]},
 {'version': '2.7.3',
  'date': '2026-04-17',
  'title': "What's New in v2.7.3",
  'kind': 'feature',
  'sections': [{'heading': "What's New in v2.7.3"},
               {'heading': 'Complete results in every market',
                'intro': [('Apple sometimes returns incomplete results for a keyword in some '
                           'countries. RespectASO now notices and takes the full list from '
                           "Apple's public App Store search page instead, so you get complete "
                           'results in every market.')]},
               {'heading': 'MCP Server — 19 Tools for AI Assistant Integration',
                'intro': [('RespectASO Pro now includes a built-in MCP (Model Context Protocol) '
                           'server that lets AI assistants like Claude Desktop and Cursor '
                           'perform ASO tasks directly. 19 tools cover the full workflow: '
                           'keyword research, difficulty/popularity scoring, opportunity '
                           'analysis, competitor analysis, app tracking, metadata simulation, '
                           'and more. Configure it in Settings → MCP Integration.')]},
               {'heading': 'Export Competitor Apps from Dashboard',
                'intro': [('The CSV export now includes the top competitor apps for each '
                           'keyword — with their names, ratings, review counts, and prices. See '
                           "exactly who you're competing against without leaving your "
                           'spreadsheet.')]},
               {'heading': 'Better Support for Non-English Markets',
                'intro': [('Keyword research now properly handles accented '
                           'characters (é, ñ, ü, etc.) and language-specific word boundaries, '
                           'improving accuracy for French, Spanish, German, Portuguese, and '
                           'other non-English App Stores.')]},
               {'heading': 'Session Timestamps in Local Timezone',
                'intro': [('AI Researcher, AI Competitor, and ASO Simulator sessions now '
                           'display timestamps in your local timezone instead of UTC.')]},
               {'heading': 'Update Notifications on Every Tab',
                'intro': [('The version update banner now appears on all tabs (Dashboard, Apps, '
                           'Opportunity, Methodology, and Pro features), not just the '
                           'Dashboard.'),
                          '---',
                          ('<strong>Download:</strong> Mount the DMG, drag RespectASO to '
                           'Applications, and launch. Requires macOS with Apple Silicon (M1 or '
                           'later).')]}]},
 {'version': '2.6.0',
  'date': '2026-04-15',
  'title': 'Native Apple Silicon Support',
  'kind': 'feature',
  'sections': [{'heading': '',
                'intro': ['Native Apple Silicon Support',
                          ('RespectASO now runs natively on Apple Silicon Macs (M1, M2, M3, M4) '
                           '— no Rosetta 2 translation needed. The app launches faster and uses '
                           'less memory.'),
                          'Improved Update Notifications',
                          ('Release notes in the update banner now display with clean '
                           'formatting instead of showing raw text symbols.'),
                          'Requirements',
                          'macOS 12 (Monterey) or later, Apple Silicon Mac (M1 or later).']}]},
 {'version': '2.5.0',
  'date': '2026-04-13',
  'title': "What's New in v2.5.0",
  'kind': 'feature',
  'sections': [{'heading': "What's New in v2.5.0"},
               {'heading': 'Smarter AI Keyword Suggestions',
                'items': [('<strong>Better titles and subtitles</strong> — The AI now generates '
                           'more natural, human-readable app names instead of keyword salad. '
                           'Titles like "AI Grammar Checker Keyboard" instead of "Grammar Check '
                           'Fix Tool App". Every word must dual-purpose: sound natural AND '
                           'target a high-opportunity keyword.'),
                          ('<strong>Better use of every character</strong> — Title and subtitle '
                           'now target 25–30 characters (previously could be much shorter), and '
                           'the keyword field targets 97+ characters. The AI works harder to '
                           'fill every available character with meaningful keywords instead of '
                           'leaving space unused.'),
                          ('<strong>No more abbreviations</strong> — The AI no longer shortens '
                           'words like "Keyboard" to "Keybd" or "Manager" to "Mgr". Only '
                           'universally recognized abbreviations (AI, GPS, PDF, etc.) are '
                           'allowed.'),
                          ('<strong>Smarter keyword field design</strong> — The keyword field '
                           'is now treated as a complement to the title and subtitle, not a '
                           'dumping ground. The AI considers which cross-field combinations '
                           'each keyword field word creates with title/subtitle words, '
                           'prioritizing words that form phrases people actually search.')]},
               {'heading': 'Improved Cross-Field Combination Discovery',
                'items': [('<strong>Better combination quality</strong> — All three AI tabs '
                           '(Simulator, Researcher, Competitor) now share the same quality gate '
                           'for cross-field keyword combinations. The AI filters out '
                           'nonsensical word pairs (like "tracker running") and keeps natural '
                           'search phrases (like "running tracker").'),
                          ('<strong>Both word orderings considered</strong> — The AI now '
                           'evaluates phrases in both directions (e.g., "budget planner" and '
                           '"planner budget") and picks the one people actually search.'),
                          ('<strong>3-word long-tail combinations</strong> — In addition to '
                           '2-word pairs, the AI now discovers valuable 3-word search phrases '
                           '(e.g., "daily calorie tracker") by mixing words across metadata '
                           'fields.')]},
               {'heading': 'Faster Re-Simulations and Refinements',
                'items': [('<strong>Faster follow-up runs</strong>: Re-simulating or refining '
                           'suggestions is now significantly faster.'),
                          ('<strong>Clearer refinement process</strong>: The Refine panel now '
                           'explains that it writes new suggestions and keeps the keyword '
                           'scores you have, so you know what to expect.')]},
               {'heading': 'Ranking Effectiveness Scores Only the Keywords You Rank For',
                'items': [('<strong>Honest scoring for unranked keywords</strong> — The ranking '
                           'effectiveness score no longer gives free points for keywords you '
                           "don't rank on. Previously, an app with zero rankings on hard "
                           'keywords could still show a score of 20–30; now it correctly shows '
                           'near zero. You earn ranking effectiveness by actually ranking, not '
                           'just by targeting difficult keywords.')]},
               {'heading': 'Better Competitor Analysis',
                'items': [('<strong>Nonsense keyword filtering</strong>: The AI now removes '
                           'meaningless phrases taken from competitor metadata, so they no '
                           'longer clutter results.'),
                          ('<strong>App context in results</strong> — Competitor analysis now '
                           'shows app rating, release date, last update, and version info, '
                           'giving you more context about each competitor.'),
                          ('<strong>Source labels show field origins</strong> — Combination '
                           'keywords now show exactly which metadata fields they come from '
                           '(e.g., "Title + KF", "Subtitle + Title") instead of a generic '
                           '"Combination" label.')]},
               {'heading': 'UI Improvements',
                'items': [('<strong>Copy any keyword</strong> — Every keyword in the results '
                           'tables now has a copy button so you can quickly grab keywords for '
                           'your metadata.'),
                          ('<strong>Clearer section descriptions</strong> — The "Keyword '
                           'Opportunities" and "Metadata Coverage Analysis" sections now have '
                           'better descriptions explaining what each section shows and how to '
                           'use it.'),
                          ('<strong>More visible selection borders</strong> — Selected '
                           'title/subtitle combo cards now have more visible borders so you can '
                           'clearly see which combination is being analyzed.'),
                          ('<strong>App context display</strong> — The Simulator now shows your '
                           "app's rating, release date, last update, version, and seller below "
                           'the app selector, so you have full context without leaving the '
                           'page.')]}]},
 {'version': '2.4.0',
  'date': '2026-04-09',
  'title': 'Smarter AI Keyword Discovery',
  'kind': 'feature',
  'sections': [{'heading': "What's New"},
               {'heading': 'Smarter AI Keyword Discovery',
                'intro': [('All three AI features (Researcher, Competitor Analyzer, Simulator) '
                           'now use a more intelligent approach to discover keywords. The AI '
                           'receives richer context about competitor apps, resulting in '
                           'higher-quality keyword suggestions that better reflect real user '
                           'search behavior.')]},
               {'heading': 'Source Tooltips',
                'intro': [('Hovering over any source badge in keyword tables now shows a '
                           'helpful explanation of where that keyword came from and what it '
                           'means — making results easier to understand at a glance.')]},
               {'heading': 'Scrollable Keyword Tables',
                'intro': [('Keyword tables in all AI tabs now scroll vertically with sticky '
                           'column headers, keeping long result lists manageable without losing '
                           'track of which column is which.')]},
               {'heading': 'More Keywords Generated',
                'intro': [('All AI features now discover more keyword opportunities per '
                           'analysis, giving you a broader view of your niche.')]},
               {'heading': 'Improvements',
                'items': ['Improved tooltip descriptions to be more accurate and intuitive']}]},
 {'version': '2.3.2',
  'date': '2026-04-08',
  'title': 'Scoring Consistency',
  'kind': 'patch',
  'sections': [{'heading': 'Scoring Consistency',
                'intro': [('All four core metrics — popularity, difficulty, opportunity, and '
                           'estimated downloads — now produce identical results across every '
                           "tab and table in the application. Whether you're viewing a keyword "
                           'on the Dashboard, in Opportunity analysis, or through any of the '
                           'AI-powered tools (Researcher, Competitor Analyzer, Simulator), '
                           "you'll see the same scores for the same keyword in the same "
                           'localization.')]},
               {'heading': 'What changed',
                'items': [('<strong>Consistent download estimates across all views.</strong> '
                           'Previously, AI tab tables could display slightly different download '
                           'ranges than the Dashboard for the same keyword. All views now show '
                           'the same range.'),
                          ('<strong>Decimal precision in download estimates.</strong> Download '
                           'ranges now display with consistent decimal precision across all '
                           'tabs (e.g., "0.9–3.7/day" instead of rounded "&lt;1–4/day").'),
                          ('<strong>Metadata Coverage scores match the Dashboard.</strong> '
                           'Popularity, difficulty and opportunity in the Metadata Coverage '
                           'Analysis now match the Dashboard exactly.')]}]},
 {'version': '2.3.1',
  'date': '2026-04-06',
  'title': 'New',
  'kind': 'patch',
  'sections': [{'heading': 'Fixes',
                'items': [('Fix: Bulk refresh no longer creates phantom keyword results across '
                           'wrong countries (#3)'),
                          ('Fix: Bulk refresh respects country filter from Search History '
                           'section'),
                          ('Fix: Bulk refresh now runs in the background, so you can keep '
                           'using the app while it runs'),
                          ('Fix: "All Apps" refresh now correctly includes all tracked '
                           'keywords')]},
               {'heading': 'New',
                'items': ['X (@sinecanswork) link added to footer',
                          'YouTube feature request card on Settings tabs (Pro)']}]},
 {'version': '2.3.0',
  'date': '2026-04-06',
  'title': 'YouTube demos and polish across the Pro pages',
  'kind': 'feature',
  'sections': [{'heading': "What's New",
                'items': ['YouTube demo links on all Pro feature promo pages',
                          'Prominent "Download Pro" button on free/Docker promo pages',
                          'Direct .dmg download (no more redirect to GitHub releases page)',
                          'Docker warning made more visible on Pro promo tabs']}]},
 {'version': '2.2.1',
  'date': '2026-03-27',
  'title': 'Update banner fixed in the native Mac app',
  'kind': 'patch',
  'sections': [{'heading': 'Fixes',
                'items': [('<strong>Fix update banner not appearing in native macOS '
                           'app</strong>: the banner now appears when a new version is out.'),
                          ('<strong>Add visible error hint</strong> when the update check fails '
                           '— Dashboard now shows a subtle "Unable to check for updates" '
                           'message instead of silent failure.'),
                          ('<strong>Add file logging for native app</strong> — errors are '
                           'logged to <code>~/Library/Application '
                           'Support/RespectASO/respectaso.log</code> for diagnostics.')]}]},
 {'version': '2.2.0',
  'date': '2026-03-27',
  'title': 'Keyword text search in your dashboard history',
  'kind': 'feature',
  'sections': [{'heading': "What's New",
                'items': [('<strong>Keyword text search</strong> in dashboard history — type a '
                           'word and press Enter to filter results across all pages. Works with '
                           'all existing filters (insight, popularity, difficulty, country), '
                           'pagination, sorting, and CSV export.')]},
               {'heading': 'Fixes',
                'items': [('Fixed About dialog showing hardcoded version instead of actual app '
                           'version'),
                          'Fixed download estimates chart rendering',
                          'Fixed country filter dropdown behavior']}]},
 {'version': '2.1.1',
  'date': '2026-03-26',
  'title': 'Bug Fixes',
  'kind': 'patch',
  'sections': [{'heading': 'Bug Fixes',
                'items': [('<strong>Country filter</strong>: Fixed the country dropdown in '
                           'Search History not responding after performing a new search.'),
                          ('<strong>Download estimates chart</strong>: Fixed the "Estimated '
                           'Downloads by Position" chart not appearing when expanding keyword '
                           'details.')]},
               {'heading': 'Full Changelog',
                'intro': ['https://github.com/respectlytics/respectaso/compare/v2.1.0...v2.1.1']}]},
 {'version': '2.1.0',
  'date': '2026-03-26',
  'title': 'Dashboard Filters on Every Page',
  'kind': 'feature',
  'sections': [{'heading': "What's New"},
               {'heading': 'Dashboard Filters on Every Page',
                'items': [('Insight, popularity, and difficulty filters now work across all '
                           'pages (not just the first 25 results)'),
                          'Filter count shows "X of Y matching" for clarity',
                          'Filters stay set when you switch tabs']},
               {'heading': 'CSV Export Fix',
                'items': [('Export now lists each keyword and country once, with its latest '
                           'result, matching what the dashboard shows'),
                          'Export respects all active filters']},
               {'heading': 'Opportunity Tab Persistence',
                'items': [('Switching tabs during a multi-country scan no longer loses the '
                           'countries already finished')]},
               {'heading': 'Other',
                'items': ['Docker version remains fully functional']}]},
 {'version': '1.5.1',
  'date': '2026-03-14',
  'title': 'Bug Fixes',
  'kind': 'patch',
  'sections': [{'heading': 'Bug Fixes'},
               {'heading': 'Critical: Auto-refresh daily updates silently failing',
                'intro': [('The daily refresh was silently failing on every keyword. The '
                           'progress bar showed 100% completion, but no data was actually '
                           'updated. It works again.')]},
               {'heading': 'How to Update',
                'intro': ['``<code>bash docker compose pull docker compose up -d </code>``',
                          'Or if you built from source:',
                          ('``<code>bash git pull docker compose build docker compose up -d '
                           '</code>``'),
                          ('After updating, your daily auto-refresh will start working '
                           'correctly. You should see new data points appearing in trend charts '
                           'within 24 hours.')]}]},
 {'version': '1.5.0',
  'date': '2026-03-12',
  'title': 'Brand Keyword Detection',
  'kind': 'feature',
  'sections': [{'heading': "What's New"},
               {'heading': 'Brand Keyword Detection',
                'items': [('<strong>Automatic brand identification</strong>: RespectASO now '
                           "recognizes brand keywords, where Apple puts the brand's own app "
                           'first by its name'),
                          ('<strong>Brand badge</strong> — Brand keywords are clearly labeled '
                           'in search results on both Dashboard and Opportunity pages'),
                          ("<strong>Smarter difficulty scoring</strong>: A brand's own app at #1 "
                           'no longer makes its keyword look easy'),
                          ('<strong>Methodology documentation</strong> — Full explanation of '
                           'brand detection added to the Methodology page')]},
               {'heading': 'Download Model Recalibration',
                'items': [('<strong>Three-component model</strong> — Downloads = Searches x '
                           'Tap-Through Rate x Conversion Rate, providing more realistic '
                           'estimates'),
                          ('<strong>Realistic conversion rates</strong> — CVR narrowed to 5–20% '
                           '(previously 35–55%), better reflecting real-world App Store install '
                           'behavior'),
                          ('<strong>Position-based tap-through</strong> — Position #1 receives '
                           '~30% of taps, dropping to ~1.3% by position #10'),
                          ('<strong>Market-size scaling</strong>: Download estimates now take '
                           "each country's market size into account")]},
               {'heading': 'Algorithm Improvements',
                'items': [('<strong>Better title matching</strong>: Exact phrases, all the '
                           'words and partial matches in competitor titles are told apart, with '
                           'fewer false matches'),
                          ('<strong>7 difficulty factors</strong>: Rating volume, dominant '
                           'players, rating velocity, keyword in titles, star ratings, market '
                           'maturity and publisher diversity'),
                          ('<strong>Cleaner download charts</strong> — Removed the "Raw: X → '
                           'adjusted" override note from download estimate displays')]},
               {'heading': 'YouTube Channel Visibility',
                'items': [('<strong>Navigation link</strong> — "The Creator Behind" YouTube '
                           'channel link added to the nav bar with a YouTube icon'),
                          ('<strong>Methodology callout</strong> — New section on the '
                           'Methodology page highlighting the YouTube channel'),
                          ('<strong>Bolder footer</strong> — YouTube pill in the footer now has '
                           'a red glow for better visibility')]},
               {'heading': 'Upgrade',
                'intro': [('``<code>bash docker compose pull &amp;&amp; docker compose up -d '
                           '</code>``')]}]},
 {'version': '1.4.1',
  'date': '2026-03-11',
  'title': 'Patch release with tested UX and search improvements.\\n\\n- Footer: YouTube link '
           'ordering/s…',
  'kind': 'patch',
  'sections': [{'heading': '',
                'intro': [('Patch release with UX and search improvements: tidier YouTube links '
                           'in the footer, Search History sorted across every page, and a '
                           'keyword searched again the same day comes back without a wait. '
                           'Thanks to @4mitabh, who proposed it (PR #2).')]}]},
 {'version': '1.4.0',
  'date': '2026-02-27',
  'title': 'Search History Filtering',
  'kind': 'feature',
  'sections': [{'heading': "What's New"},
               {'heading': 'Search History Filtering',
                'items': [('Insight filter: multi-select dropdown to filter by Sweet Spot, Good '
                           'Target, Hidden Gem, etc.'),
                          'Popularity and Difficulty threshold dropdowns',
                          'Match counter and Clear All button']},
               {'heading': 'Search Results UX Redesign',
                'items': ['Tabbed view for multi-country search results',
                          'Auto-clear search field, dismiss button, Escape key support',
                          'Streamlined single ad placement (banner only)']},
               {'heading': 'Data Integrity',
                'items': [('Refreshing a keyword the same day updates its row instead of '
                           'adding a duplicate'),
                          "Saving from the Opportunity tab keeps a keyword's trend history"]},
               {'heading': 'UX Polish',
                'items': ['Tooltips are no longer cut off',
                          'Filter state resets cleanly on page refresh',
                          'Improved banner copy and CSV attribution']},
               {'heading': 'Bug Fixes',
                'items': ['Fixed searching again for a keyword searched on an earlier day',
                          'Fixed an error in the filter bar',
                          "Fixed the filter's match count, which counted competitor rows too"]}]},
 {'version': '1.3.0',
  'date': '2026-02-26',
  'title': 'Country Filter on Search History',
  'kind': 'feature',
  'sections': [{'heading': "What's New"},
               {'heading': 'Country Filter on Search History',
                'intro': [('You can now filter your search history by country using a dropdown '
                           'in the history toolbar.')],
                'items': [('<strong>Country dropdown</strong> appears on the right side of the '
                           'Search History header, alongside Reload, Export CSV, and other '
                           'actions'),
                          ('<strong>Smart filtering</strong> — only shows countries that '
                           'actually have search results'),
                          ('<strong>Persistent selection</strong>: Your chosen country filter '
                           'is remembered between visits'),
                          ('<strong>Works with all features</strong> — pagination, CSV export, '
                           'and app filter all respect the active country selection'),
                          'Changing the app filter preserves your country selection',
                          'Selecting a country resets pagination to page 1']},
               {'heading': 'How to Update',
                'intro': ['``<code>bash docker compose pull docker compose up -d </code>``']}]},
 {'version': '1.2.1',
  'date': '2026-02-25',
  'title': 'Bug Fix',
  'kind': 'patch',
  'sections': [{'heading': 'Bug Fix',
                'items': [('<strong>Fix table sorting for columns with trend arrows</strong>: '
                           'Rank, Popularity and Difficulty now sort correctly when a trend '
                           'arrow sits beside the number. A rank like <code>#4 (↑4)</code> '
                           'used to sort as <code>44</code>.')]}]},
 {'version': '1.2.0',
  'date': '2026-02-25',
  'title': 'Trend Chart Improvements',
  'kind': 'feature',
  'sections': [{'heading': "What's New"},
               {'heading': 'Trend Chart Improvements',
                'items': [('Full trend chart with proper Y-axis labels, horizontal grid lines, '
                           'and auto-scaled ranges'),
                          ('Rank plotted on chart as a secondary Y-axis (right side) with '
                           'inverted scale'),
                          ('Vertical axis titles: Popularity / Difficulty (left) and Rank '
                           '(right)'),
                          ('All dates shown on X-axis (up to 10 smart ticks for longer '
                           'histories)'),
                          'Bigger chart and history table for better readability',
                          'Sticky table headers with backdrop blur']},
               {'heading': 'UI Polish',
                'items': ['Close button (X) on trend panels instead of auto-close',
                          'Version display in footer next to the GitHub link',
                          'Trend arrow formatting: cleaner format with parentheses',
                          'Zero-delta values no longer show a distracting equals sign',
                          ('Fixed alignment of rank, popularity, and difficulty values with '
                           'trend arrows')]}]},
 {'version': '1.1.0',
  'date': '2026-02-25',
  'title': 'Automatic Version Update Check',
  'kind': 'feature',
  'sections': [{'heading': "What's New"},
               {'heading': 'Automatic Version Update Check',
                'intro': [('RespectASO now automatically checks GitHub for newer releases when '
                           'you open the Dashboard.')],
                'items': [('<strong>Update banner</strong> — If a newer version is available, a '
                           'subtle purple banner appears at the top of the Dashboard showing '
                           'your current version and the latest available version.'),
                          ('<strong>One-click instructions</strong> — The banner links directly '
                           'to the "Updating to a New Version" section on the Setup page with '
                           'step-by-step commands.'),
                          ('<strong>Non-intrusive</strong>: If GitHub cannot be reached, '
                           'nothing is shown, and nothing interrupts your work.')]}]},
 {'version': '1.0.3',
  'date': '2026-02-25',
  'title': 'Bug Fix',
  'kind': 'patch',
  'sections': [{'heading': 'Bug Fix',
                'items': [('<strong>Removed the old <code>/history/</code> page</strong>: '
                           'Search History lives on the Dashboard, and the old address showed '
                           'a stale, incomplete view. (Fixes #1)')]},
               {'heading': 'What changed',
                'items': ['The CSV export keeps working from the Dashboard']},
               {'heading': 'Upgrade',
                'intro': [('Pull the latest image and restart: ``<code>bash docker compose pull '
                           '&amp;&amp; docker compose up -d </code>``')]}]},
 {'version': '1.0.2',
  'date': '2026-02-23',
  'title': 'Quick Start and setup fixes',
  'kind': 'patch',
  'sections': [{'heading': 'Fixes',
                'items': [('<strong>Quick Start uses <code>-d</code> flag</strong> — runs in '
                           "background, doesn't block the terminal"),
                          ('<strong>Added explicit "Open in your browser → http://localhost" '
                           'step</strong> — no guessing needed'),
                          ('<strong>Update instructions fixed</strong> — now uses proper '
                           '<code>down → build --no-cache → up -d</code> flow (matches the '
                           'in-app setup page)')]}]},
 {'version': '1.0.1',
  'date': '2026-02-23',
  'title': 'UX Fix',
  'kind': 'patch',
  'sections': [{'heading': 'UX Fix',
                'items': [('<strong>Quick Start now uses <code>docker compose up</code> '
                           '(foreground)</strong> instead of <code>docker compose up -d</code> '
                           '— the ready message with <code>http://localhost</code> appears '
                           'directly in your terminal'),
                          'Simplified startup banner to make the URL unmissable',
                          ('Background mode (<code>-d</code>) documented as optional '
                           'alternative')]}]},
 {'version': '1.0.0',
  'date': '2026-02-23',
  'title': 'RespectASO v1.0.0 — Initial Release',
  'kind': 'feature',
  'sections': [{'heading': 'RespectASO v1.0.0 — Initial Release',
                'intro': [('<strong>Free, open-source, self-hosted ASO keyword research '
                           'tool.</strong>')]},
               {'heading': 'Features',
                'items': [('<strong>Keyword Research</strong> — Search any keyword across 40+ '
                           'App Store countries'),
                          ('<strong>Popularity Score</strong> (0–100) — 6-signal estimation '
                           "using Apple's Search Ads framework"),
                          ('<strong>Difficulty Score</strong> (0–100) — 7-factor competitive '
                           'analysis'),
                          ('<strong>Download Estimates</strong>: Estimated daily downloads at '
                           'each ranking position'),
                          ('<strong>Country Opportunity Finder</strong> — Compare keyword '
                           'performance across all supported countries'),
                          ('<strong>Keyword History</strong> — Save and revisit past research '
                           'with full result snapshots'),
                          '<strong>CSV Export</strong> — Export results for external analysis',
                          ('<strong>Multi-Country Search</strong> — Analyze keywords in '
                           'multiple markets simultaneously')]},
               {'heading': 'Privacy',
                'items': [("<strong>No API keys required</strong> — Uses Apple's public iTunes "
                           'Search API'),
                          '<strong>Self-hosted</strong> — All data stays on your machine',
                          ('<strong>No tracking</strong> — Zero analytics, no external requests '
                           "beyond Apple's API")]},
               {'heading': 'Quick Start',
                'intro': [('```bash git clone https://github.com/respectlytics/respectaso.git '
                           'cd respectaso docker compose up -d')]},
               {'heading': 'Open http://localhost in your browser', 'intro': ['```']},
               {'heading': 'License', 'intro': ['AGPL-3.0']}]}]


def latest() -> dict:
    """The newest release entry (the running version's notes)."""
    return RELEASES[0]


def _last_seen_path() -> Path:
    return Path(settings.DATA_DIR) / _LAST_SEEN_FILENAME


def get_last_seen_version() -> str:
    try:
        return _last_seen_path().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def mark_seen(version: str | None = None) -> None:
    """Record that the user has seen the notes for `version` (default: now)."""
    try:
        _last_seen_path().write_text(
            (version or settings.VERSION) + "\n", encoding="utf-8"
        )
    except OSError as e:  # A failed write must never break a page render.
        logger.debug("Could not persist whats-new state: %s", e)


def should_show_notice() -> bool:
    """One-time "see what's new" notice, only right after an update to a newer minor or major
    version (or a newer version whose entry sets ``notice: True``).

    Silent, and the running version recorded, in every other case: a new install (no version
    recorded yet: it has nothing "new" to announce, owner 2026-12-18), the same version, a patch
    update, an older version started over a newer one, and a version that cannot be read.
    """
    from .desktop_bridge import version_key

    current = settings.VERSION
    last = get_last_seen_version()
    if last == current:
        return False
    now, before = version_key(current), version_key(last)
    if now is None or before is None or now <= before:
        mark_seen(current)
        return False
    override = latest().get("notice") if latest().get("version") == current else None
    show = bool(override) if override is not None else now[:2] != before[:2]
    if not show:
        mark_seen(current)
    return show
