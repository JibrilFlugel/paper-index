# Evaluation: clone vs. real OptiBot

Measured 2026-12-25 against the live OptiSigns product (trial account) and the deployed clone
(https://paper-index-jade.vercel.app, same `kb.chat.ask` path and File Search store
`fileSearchStores/optisignssupportdocs-wn11btivdg8m`). Answer texts are verbatim.

## Method

- **Ground truth:** 6 questions asked to the real OptiBot widget inside app.optisigns.com (2026-12-25).
  The YouTube question was the brief's sample; the rest span apps, troubleshooting, and account admin.
- **Clone:** same question set through `kb.chat.ask` with the shipped system prompt and the 399-document
  store. All six answers were produced by the fallback model `gemini-3.5-flash-lite` because the primary
  `gemini-helium` was returning 503/429 (quota) during the evaluation; that is why several clone answers
  carry inline markdown links instead of the `Article URL:` lines a primary-model answer produces.
- **Content overlap:** Jaccard / ground-truth recall / clone precision over lowercase content words
  (stop-words removed) — a crude signal only, since OptiBot answers are very terse.
- **Retrieval:** a 17-question benchmark (question → target article ID fixed from the article titles in
  advance) run through the store with the `file_search` tool at temperature 0. Rank = position of the
  target article among the documents grounding the answer (`grounding_metadata.grounding_chunks`), the
  closest thing the API exposes to a retrieval result; raw top-k is not returned.

## Answer comparison

| Question | Same article cited? | Content overlap (J / recall / prec) | Verdict |
|---|---|---|---|
| YouTube | yes (360051014713) | 0.22 / 0.40 / 0.33 | close |
| Screen offline | yes (360016484473) | 0.21 / 0.39 / 0.32 | partial |
| Embed app | yes (360035815114) | 0.19 / 0.40 / 0.27 | close |
| Power BI | yes (360024859713) | 0.29 / 0.56 / 0.38 | close |
| Google Slides | yes (360050642833) | 0.26 / 0.69 / 0.30 | close |
| Account owner | n/a | n/a | n/a |

Caveats for the answer verdicts: the clone answers are shorter on purpose (system prompt caps them at five
bullet points); omissions below are detail loss, not wrong steps. No fabricated step was found in any of
the six clone answers.

### Per-question notes

- **YouTube** — Same path and options. Misses the “+ Create” wording, auto-filled asset name/preview, and the trim formats (90, 1:30, 1m30s).
- **Screen offline** — Clone has the 10-min / 30-s heartbeat rule and 2 of OptiBot's 4 causes, none of its 4 fixes. The scraped article body (190 words, Zendesk API) does not contain the causes/fixes OptiBot gave. OptiBot also first answered account-aware (“0 screens paired”).
- **Embed app** — Same steps. Misses the article's tips: plain URLs → Website app, login-protected content → Web Scripting.
- **Power BI** — Same path (Pro Plus, Direct Login vs Service Principal, browse or paste URL, save, assign). Misses rotate ≤20 pages, duration, filters, update interval, Kiosk Mode/Engage caveat.
- **Google Slides** — Same path, public vs private decks handled. Slightly less detail (auto-advance per slide, aspect ratio).
- **Account owner** — OptiBot gated the request behind an Approve / Deny action prompt; the clone gives the documented steps citing article 4404616314515.

## Retrieval benchmark

- **Recall@1 = 17/17, MRR = 1.000.** Target article grounded first in every query.
- Documents grounding an answer: 1 doc ×5, 2 docs ×8, 3 docs ×3, 4 docs ×1. Extra documents were
  topically adjacent (e.g. operational schedules → its troubleshooting article; Website app → Advanced
  Website app; Raspberry Pi WiFi → Pi WiFi + 802.1x enterprise WiFi + other wifi articles), with the
  target still first.
- On the 6 answer questions, the target article was the first grounding source in all 5 doc-answerable
  questions, and the account-owner question returned only article 4404616314515.
- The offline-screen content gap is therefore not a retrieval miss: the correct article (360016484473)
  was retrieved first; its Zendesk API body is thinner than what OptiBot answered from.

| Benchmark question | Target | Rank | Docs retrieved |
|---|---|---|---|
| How do I add a team member to my account? | 360016990233 | 1 | 360016990233, 360034883113 |
| How do I use Canva with OptiSigns? | 1500005888781 | 1 | 1500005888781, 4404151402899 |
| How do I create a playlist? | 28295104605843 | 1 | 28295104605843, 28295074995859 |
| How do I create a split screen layout? | 360026559573 | 1 | 360026559573 |
| How do I display an RSS feed on my screen? | 360037965133 | 1 | 360037965133 |
| How do I use the Website App to display URLs? | 360016382473 | 1 | 360016382473, 5149077938835 |
| How do I use content tags in a playlist? | 20879903340947 | 1 | 20879903340947 |
| How do I set up operational schedules with HDMI-CEC? | 28598173096723 | 1 | 28598173096723, 48241081473043 |
| How do I install or update the OptiSigns player on a Raspberry Pi? | 1500009382101 | 1 | 1500009382101, 360034379693 |
| How do I create nested playlists? | 360043621953 | 1 | 360043621953, 28295074995859 |
| How do I display content from a website that requires a login? | 360037391854 | 1 | 360037391854, 1500012522362 |
| How do I install the OptiSigns player on an Android box? | 1500008112642 | 1 | 1500008112642, 1500011891542, 1500004699122 |
| How do I set up OptiSigns on an Amazon Fire TV Stick? | 360016174554 | 1 | 360016174554 |
| How do I enable auto-start on a Fire TV Stick 4K Gen 2? | 23274673797139 | 1 | 23274673797139, 1500009042742, 360025626853 |
| How do I schedule content to play at specific times? | 360016981853 | 1 | 360016981853, 360016375153, 20062273670163 |
| How do I show my Google Calendar on a screen? | 360019517953 | 1 | 360019517953 |
| How do I connect a Raspberry Pi to WiFi? | 360056627833 | 1 | 360056627833, 4411743936147, 38680194603155, 32272215514131 |

## Verbatim answers

Each pair below is the real OptiBot answer followed by the clone's answer for the same question.

### YouTube — “How do I add a YouTube video?”

**OptiBot:**

```text
Files/Assets > + Create > Apps > YouTube. Paste your watch, youtu.be, or Shorts link into the URL field. The asset name fills automatically from the video title. Preview appears right away. Save, then assign the asset to a screen, playlist, or schedule. Options (both off by default): Caption shows owner-added closed captions. Mute silences this video only. Start At / End At trim playback (accepts 90, 1:30, or 1m30s). For more details: Play YouTube videos and Shorts on digital signs with OptiSigns https://support.optisigns.com/hc/en-us/articles/360051014713
```

**Clone** (`gemini-3.5-flash-lite`, 78.0 s):

```text
To add a YouTube video to your OptiSigns account, follow these steps:

* Go to the OptiSigns portal, navigate to **Files/Assets**, and select **Apps**.
* Search for and select the **YouTube** app.
* Enter a **Name** for your asset and paste your YouTube video, share, or Shorts link into the **URL** field.
* Customize any optional settings, such as **Display Options** (Captions, Mute) or **Playback Options** (Start At, End At).
* Click **Save** to store the video in your **Files/Assets**.

For more details, check out the full guide here: [Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns](https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns)
```

### Screen offline — “Why is my screen offline?”

**OptiBot:**

```text
Common reasons a screen shows offline (no heartbeat for 10+ minutes): The OptiSigns player app is not running on the device. Network or firewall blocks the device from reaching OptiSigns. Operational Schedule has powered the screen off. Device never finished its first content download or pairing. Quick fixes: On the device, open the OptiSigns app and confirm it connects. Test the network (try mobile hotspot or Ethernet). Check the screen's Operational Schedule in the portal. Refresh or reboot the screen from the portal once it's back online. For more details: Fix screen showing offline in OptiSigns portal https://support.optisigns.com/hc/en-us/articles/360016484473
```

**Clone** (`gemini-3.5-flash-lite`, 12.8 s):

```text
Your screen shows as "Offline" on the web portal if the OptiSigns application hasn't communicated with the portal for over 10 minutes (status updates occur every 30 seconds). 

Common reasons include:
* **App State:** The OptiSigns app is not currently open on your device, even if the hardware itself is powered on.
* **Network Issues:** The device has lost its internet connectivity or Wi-Fi/Ethernet connection.

For more details, check out the [Why Does My Screen Show as "Offline" on the Web Portal?](https://support.optisigns.com/hc/en-us/articles/360016484473-Why-Does-My-Screen-Show-as-Offline-on-the-Web-Portal) guide.
```

### Embed app — “How do I use the Embed app?”

**OptiBot:**

```text
Files/Assets > + Create > Apps > Embed. Paste your HTML iframe embed code into the field and save. Assign the asset to a screen, playlist, or schedule. Tips from the article: Use this for services that give embed/iframe codes (Google Calendar, social posts, Canva, etc.). Plain URLs go in the Website app instead. Login-protected content won't work; use Web Scripting for that. For more details: Display embed codes (YouTube, Google Calendar, social media) on signs https://support.optisigns.com/hc/en-us/articles/360035815114
```

**Clone** (`gemini-3.5-flash-lite`, 11.4 s):

```text
To use the Embed app to display content such as YouTube videos, Google Slides, calendars, or social media posts, follow these steps:

* Go to **File/Assets** in your OptiSigns portal.
* Click **Apps**, then select **Embed**.
* Give your asset a name for organizational purposes.
* Copy the embed code from the external content provider on the internet and paste it into the **Embed Code** field.
* Click **Save**.

Once created, you can assign this asset directly to your screens, playlists, or schedules. For more details, check out the full guide here: [How to use Embed App](https://support.optisigns.com/hc/en-us/articles/360035815114-How-to-use-Embed-App).
```

### Power BI — “How do I display a Microsoft Power BI dashboard?”

**OptiBot:**

```text
Files/Assets > + Create > Apps > Power BI (Pro Plus or higher). Connect: sign in with Microsoft (Direct Login) or pick a Service Principal. Paste the report URL or browse and select it. Choose pages to rotate (up to 20) and set duration. Add filters if needed, set update interval, then Save. Assign to a screen, playlist, or schedule. Kiosk Mode (touch) needs the Engage add-on and works on single-page reports only. For more details: Display Power BI dashboards on TV screens with filters and service principal https://support.optisigns.com/hc/en-us/articles/360024859713
```

**Clone** (`gemini-3.5-flash-lite`, 6.5 s):

```text
To display a Microsoft Power BI dashboard or report using OptiSigns (requires a Pro Plus plan or above), follow these steps:

* Go to the **OptiSigns portal**, navigate to **Files/Assets**, and click **Apps**.
* Search for and select the **Power BI** app tile.
* Choose your authentication method (**Direct Login** with Microsoft or a configured **Service Principal**).
* Click **Browse** under the Dashboard section to select your workspace and report/dashboard, or paste the published report URL.
* Preview, name, and **Save** your app asset, then assign it to your screen or playlist.

For detailed configuration options like rotating pages, kiosk mode, or filters, check out the full guide: [How to Display Microsoft Power BI Dashboards & Reports with OptiSigns](https://support.optisigns.com/hc/en-us/articles/360024859713-How-to-Display-Microsoft-Power-BI-Dashboards-Reports-with-OptiSigns).
```

### Google Slides — “How do I display a Google Slides presentation on my screens?”

**OptiBot:**

```text
Files/Assets > + Create > Apps > Google Slides. Paste the presentation URL and save. Public decks ('Anyone with the link'): Set Update Interval and auto-advance time per slide. Private decks: Sign in with Google, choose aspect ratio and speed. Assign the asset to a screen, playlist, or schedule. For more details: Display public or private Google Slides presentations on screens https://support.optisigns.com/hc/en-us/articles/360050642833
```

**Clone** (`gemini-3.5-flash-lite`, 9.6 s):

```text
To display a Google Slides presentation on your screens using OptiSigns, follow these steps:

* **Create the Asset:** Log in to the OptiSigns portal, go to **Files/Assets → Apps**, and select **Google Slides**.
* **Enter the URL:** Paste your presentation URL into the app field. *(Note: Public presentations require a share link set to "Anyone with the link", while Private presentations will prompt you to sign in with Google for authorization).*
* **Configure Settings:** Name your asset, adjust your update intervals, slide speeds, or auto-advance preferences, and click **Save**.
* **Assign to Screen:** Go to the **Screens** tab, click **Edit** on your desired screen, change the content type to **Asset**, select your Google Slides asset, and click **Save**.

For further details and configuration options, check out the full guide here: [Article URL: https://support.optisigns.com/hc/en-us/articles/360050642833-How-to-Use-Google-Slides-with-OptiSigns].
```

### Account owner — “How do I change the account owner?”

**OptiBot:**

```text
GATED: Action requires your approval (real OptiBot asked Approve/Deny before answering an account-changing action). Article 4404616314515 exists in the clone corpus.
```

**Clone** (`gemini-3.5-flash-lite`, 8.7 s):

```text
To change the account owner in OptiSigns:

* Go to the [Account Member](https://app.optisigns.com/app/s/account-members) page.
* Click the **Change Role** (pencil) icon next to the user or admin you want to make the owner.
* Select the **Owner** role and click update.
* Type "**CONTINUE**" in the warning pop-up dialog and click **OK** to confirm.

If the previous owner has left the organization, an authorized representative will need to submit a ownership transfer request form to support@optisigns.com. 

For more details, visit: [How to Change Account Owners](https://support.optisigns.com/hc/en-us/articles/4404616314515-How-to-Change-Account-Owners).
```

## Interpretation

- **Strong:** citation agreement (5/5 comparable questions cite exactly the article OptiBot cites) and
  retrieval (17/17 first-hit). The clone reproduces OptiBot's procedure skeleton and product names.
- **Weaker:** detail depth. OptiBot includes optional settings, caveats, and the "when this fails" cases
  that the clone's terse five-bullet format drops; where the scraped article itself lacks that detail
  (Screen offline) the gap is corpus, not model.
- **By design different:** real OptiBot is account-aware (answered "0 screens paired") and gates
  account-changing requests behind Approve/Deny; the clone is documentation-only, per the brief.
- **Not measured:** fuzzier real-user phrasing, negative/out-of-scope questions, non-English, and
  per-question repeated trials (the free tier is rate-limited).
