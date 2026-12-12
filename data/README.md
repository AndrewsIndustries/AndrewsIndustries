# Header news feed

`x_news.json` is the static cache read by the header in `My Page.html`.
Despite the historical filename, it contains public news and alert feeds, not
X posts. The Automated Data Sync workflow runs `sync_X_news.py` on a schedule;
edit `FEEDS` in that script to change sources.

The ticker displays each item's source and publication time when supplied by
the feed. If a source fails, its last cached items are retained; if no usable
update is available, the sync fails without overwriting the cache. Check the
workflow logs for source errors. The initial `@SYSTEM` placeholder is ignored
until the first successful feed update.

The scheduled job needs outbound access to the configured feeds. GitHub Actions
schedules can be delayed; after deployment, run Automated Data Sync manually
from the Actions tab to populate the cache sooner.
