# Brief for generating one language's channel catalogue (Plan 20)

This is the brief each per-language agent followed when it generated a catalogue for
Plan 20 (completed; see [`README.md`](README.md)). It is kept as the method record. The
agent got this file plus a short paragraph of language specifics: the language tag, the starter's
region, the varieties to cover, and whether to enable channels.

## What the corpus is for

The service retrieves **real examples of a word or phrase spoken by native speakers**, with the
video and the timestamp. A catalogue is the list of YouTube channels the corpus is built from.
Keep channels whose videos are mostly native speakers talking: street interviews, unscripted
conversation, podcasts, interviews and talk shows, vlogs, travel with real interaction,
documentaries, journalism, public broadcasting, science and education about subjects other than the
language, and scripted comedy or drama.

**Exclude channels that are mostly about the language itself:** grammar lessons, vocabulary or
pronunciation explanations, teacher monologues aimed at learners, exam preparation, and linguistics
outreach. A search hit in a grammar lecture is not an example of use. Learner-oriented channels stay
only when their content is native people talking, such as the street interviews of the "Easy …"
series or a native-speaker conversation podcast. Keep at most two or three of those per catalogue,
and never let them dominate the enabled set.

Also exclude: channels mostly in another language, dubbed content, music, trailers and Shorts-only
channels, compilations or re-uploads of other people's content, children's cartoons, and
low-speech gaming streams.

## Read first

- `docs/channel-catalogues.md`: the schema, the curation rules, and what `enabled` does.
- `config/channels/es.json`: the reference for style (section names and descriptions, channel
  descriptions).
- The docstring of `scripts/check_channels.py`: what the checker records and the flags it sets.

## Steps

1. **Research about 35–45 candidates** with web search: "best YouTube channels in <language>"
   lists, Reddit threads from learners and natives, the language's public broadcasters, major
   podcast networks and talk shows, street-interview channels, popular vlogs and travel channels,
   documentary and science channels, and scripted comedy. Cover the varieties named in your language
   specifics. Prefer established channels with large archives of long-form videos (several minutes
   or more) and recent activity.
2. **Write the candidates** to `data/channel-checks/<lang>/candidates.txt`, one channel URL per line
   in the `https://www.youtube.com/@Handle` form, with `# name` after it.
3. **Run the checker** (only one checker process at a time on this machine; never run several in
   parallel):

   ```bash
   uv run python scripts/check_channels.py data/channel-checks/<lang>/candidates.txt \
     --language <lang> --output data/channel-checks/<lang>
   ```

   It prints one line per channel: listed videos (up to 60), the share of Shorts (under 90 s), the
   share of titles in the language, the audio language of two probed recent long videos, the
   captions found on them (`M` creator-authored, `A` original-language automatic, `-` none), the
   latest probed upload and the flags. It resumes from `records.jsonl`, so add a corrected URL to the
   candidates file and run it again rather than starting over. If a handle is `unreachable`, look up
   the correct handle and add it.
4. **Decide per channel:**
   - Drop `empty`, `wrong-language` and `shorts-or-music`, and any channel that turns out to be
     mostly about the language.
   - `titles-other-language` alone is not a problem: the audio was confirmed to be in the language.
     It often comes from YouTube's AI dubbing, where the listing shows machine-translated English
     titles. The checker reads the spoken language from the declared language when a video has
     several `-orig` (dubbed) caption tracks; this was fixed after the first wave (en, ru, de),
     whose results were re-run. From the Korean run on, the listing also asks YouTube for titles in
     the target language (`youtube:lang`), which removes most of this noise; earlier languages'
     records still carry it. That locale listing briefly also supplied durations, which broke the
     Indonesian run (its locale writes `53.48` for 53 min 48 s); since then durations come from the
     default listing and only titles from the target-language one.
   - Guessed handles are often wrong. Confirm doubtful ones with
     `uv run python -m yt_dlp --ignore-config --flat-playlist --playlist-end 3 -J "ytsearch3:<name>"`
     or a web search before you add them.
   - `inactive` and `no-source-captions` are borderline. Keep the channel, disabled, only when it is
     still clearly valuable, and say the reason in its description ("no upload since 2023, but a
     large archive of …"; "captions missing on the two probed videos"). Drop a channel with
     `no-source-captions` if nothing suggests that captions exist on other videos: the pipeline
     indexes captions, so it cannot use a channel without them. You may probe up to about 10
     borderline videos by hand with
     `uv run python -m yt_dlp --ignore-config -J --skip-download <video URL>` and read the
     `subtitles` and `automatic_captions` keys.
   - Prefer variety over redundancy: two near-identical news channels are worth less than one news
     channel and one podcast.
5. **Write `config/channels/<lang>.json`** with 15–30 channels (fewer if fewer pass; say so in the
   README rather than padding the list):
   - `schema_version` 1, `language` the bare tag, and a top-level `description` along the lines of
     "<Language> YouTube corpus for native-speech retrieval: channels where native speakers talk,
     not lessons about the language. Generated and lightly checked for Plan 20 (December 2026), not
     yet reviewed."
   - Sections with snake_case IDs and a name and description in the style of `es.json`, ordered so
     that the starter's region comes first where sections are regional. No empty sections.
   - Channel IDs are lowercase kebab-case and stable (derived from the channel name). URLs are
     `https://www.youtube.com/@Handle/videos`, using the handle exactly as the checker resolved it
     (the `handle` field).
   - `varieties`: English names of countries or regions, the starter's region first, consistent
     across the file (for example `United States`, `United Kingdom`, `Brazil`, `Portugal`,
     `Germany`, `Austria`, `Switzerland`, `France`, `Québec`, `Belgium`, `Egypt`, `Levant`, `Gulf`,
     `Maghreb`, `Modern Standard Arabic`, `Netherlands`, `Flanders`). Use `international` for
     channels whose speakers come from many regions.
   - `regions`: ISO 3166 codes of the main speakers' countries (`["MX"]`), or `[]` for a pan-regional
     channel; the rules are in `docs/channel-catalogues.md`, "Choosing `regions`".
   - `speech_style`: short labels as in `es.json`.
   - `description`: one to three concrete sentences: what the channel contributes (speakers, region,
     register, spontaneity, acoustic conditions), its limits, and any kept flag.
   - `enabled: false` for every channel, unless your language specifics say to enable a starter set.
6. **Evidence:** copy `data/channel-checks/<lang>/check.json` to
   `experiments/channel-catalogues/<lang>/check.json`, and write
   `experiments/channel-catalogues/<lang>/README.md` with these sections:
   - **Purpose:** one paragraph, linking Plan 20 and this brief.
   - **Method:** the date, the yt-dlp version (in `check.json`), the command, the checker parameters,
     and how candidates were found (the kinds of sources searched; no URLs of personal pages needed).
   - **Results:** a table with the candidates checked, the count per flag, the clean count, the
     channels kept and the channels enabled.
   - **Rejected candidates:** a table of channel and reason.
   - **Kept with a flag:** a table of channel, flag, and why it was kept.
   - **Variety labels used:** the label set and which starter region maps to which label.
   - **Enabled set:** none, or the channels with their reasons and the smoke results.
   - **Limitations:** two probes per channel, the title heuristic, a single point in time, and no
     listening.
   - **Reproduce:** the command.

   Use repository-relative paths only. No personal data, cookies, credentials or machine paths.
7. **Validate:** `uv run pytest tests/test_catalogue.py tests/test_packaging.py -q` must pass. Check
   that every channel in the catalogue has a record in `check.json` (match by handle) and that every
   kept flag appears in that channel's description.
8. **Do not** edit `docs/channel-catalogues.md`, `plans/`, `es.json`, `zh.json` or another language's
   files, and do not commit. The main session updates the trackers.
9. **Report back** in at most about 300 words: the candidates checked, the channels kept per
   section, the enabled set, notable drops and why, and anything you are unsure of that the owner
   should look at first in review.

## Enabled languages only (en, ru)

Enable about four complementary channels that are clean in the check: at least one clear,
controlled source (a broadcaster or documentary) and at least two conversational ones (interviews,
street interviews, podcasts, vlogs). At most one learner-oriented channel. Then run the bounded
smoke:

```bash
uv run python scripts/download_subtitles.py --channels config/channels/<lang>.json \
  --data-dir data/scratch/plan20-<lang> --limit 8 --scan-limit 10
```

Count the cached transcripts per enabled channel from its JSON report (`videos` with their
`channel`). Every enabled channel needs at least one. If one gets none, swap it for another clean
channel and run again. Record the per-channel counts and any failures in the README.
