# Biotech morning dashboard

A personal morning brief for computational biology, bioinformatics and biophysics:
new bioRxiv preprints, PubMed papers, startup and funding news, conferences with
countdowns, internships and quick learning bits.

It updates itself three times a day (6:00 AM, 12:30 PM, 6:30 PM IST) with a free GitHub Action, and a Refresh button can run it on demand, and is
served free by GitHub Pages, so it opens in any browser without Claude.

## Set it up (about 5 minutes)

1. Create a new **public** repository on GitHub, for example `biotech-dashboard`.
   (Free GitHub Pages needs a public repository.)
2. Upload everything in this folder, keeping the folders:
   `index.html`, `data.json`, `scripts/fetch.py`, `.github/workflows/update.yml`.
   On the web: **Add file → Upload files**, then drag the whole unzipped folder in.
   The `.github` folder is hidden on Mac; press Cmd+Shift+. in Finder to see it.
3. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, folder `/ (root)`, Save.
4. **Settings → Actions → General → Workflow permissions**: choose *Read and write permissions*, Save.
5. **Actions** tab → *Update dashboard data* → **Run workflow** once to fill it with today's data.

Your dashboard is then at `https://<your-username>.github.io/biotech-dashboard/`.
On a phone or iPad, open it in Safari → Share → *Add to Home Screen* to get an app icon.

## What updates automatically

| Section | Source |
|---|---|
| Preprints | bioRxiv API (bioinformatics, biophysics, systems biology, synthetic biology) |
| PubMed tab | NCBI E-utilities, last 3 days |
| Startup news | RSS: Fierce Biotech, GEN, Endpoints, STAT, BioPharma Dive, Labiotech, Nature Biotechnology, ScienceDaily, Phys.org, Quanta, TechCrunch, plus Google News searches (comp bio, AI-bio startups, GenomeWeb) |
| arXiv tab | arXiv q-bio (genomics, biomolecules, quantitative methods, networks) |
| India Bio Pulse | Google News India + BioSpectrum India, PubMed papers with Indian affiliations |
| Internships | Biotecnika RSS (posts about internships, fellowships, training) + your starred list |

Conferences, the hand-picked internships and the quick bits live in `index.html`
(the `events`, `jobs` and `bits` arrays). Edit them there.

## One-click Refresh

Press **Refresh** on the page. The first time, it asks for a fine-grained GitHub token limited to this repository with *Actions: Read and write* and *Contents: Read-only*. The token is kept only in your browser.

To change the update time, edit the `cron` line in `.github/workflows/update.yml`
(it is in UTC: `30 0 * * *` is 6:00 AM IST).
