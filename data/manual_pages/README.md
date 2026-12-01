# Pages saved by hand

Some sites won't serve their privacy policy to an automated browser: they show a
CAPTCHA, an "Access Denied" page, or disallow crawlers in robots.txt. The scraper
doesn't try to get around that. Instead, open the page in your own browser and
save it here.

1. List what's missing and the exact file name for each:

   ```bash
   .venv/bin/python src/03_scrape_policies.py --list-manual
   ```

2. Open each URL in your browser. Expand any collapsed sections (California /
   state rights are often in an accordion), then save:
   - **Web page:** File → Save Page As → "Webpage, Complete" or "HTML Only", named
     as listed, e.g. `trader-joe-s__policy.html`.
   - **PDF:** save it as e.g. `kroger__state_notice.pdf`.

3. Run the scraper again. Saved files are loaded instead of fetched and logged
   with `method = manual`; the file's save time is the `fetched_at_utc`.

   ```bash
   .venv/bin/python src/03_scrape_policies.py
   ```

"Webpage, Complete" also saves a `<name>_files/` folder of images and scripts next
to the `.html`. That's expected; leave it there. Only the `.html` is read, except when
the policy is embedded in a frame from a privacy-notice service (Cava's comes from
Securiti): then the page itself is nearly empty, and the largest saved frame in the
folder is used instead.

Files here stay out of git (only this README is tracked), like `data/raw/`.
A file with under 150 words of policy text (a CAPTCHA page saved by mistake) is
rejected and the document stays failed. Replacing a file loads the new one on the
next run.
