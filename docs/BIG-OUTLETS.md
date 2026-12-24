# Outlets for large events, and what their terms allow

Read on December 23, 2026, for one use: a headline and its link on a public, non-commercial page, picked by a program that keeps 45 days of headlines. This is our plain reading, not legal advice. **Feeds:** only outlets marked **allowed** are read. **Single entries** in `big_entries.json`, one headline with its link, may cite every outlet but the **refused**, also one nobody has checked; it comes off when it asks. Refusals we have read are also in `world_events/data/refusing_outlets.json`, which holds for the whole page.

On the same day we read seven more for single entries, all refusing: KWCH, KOTA, WJLA, The Epoch Times and bdnews24 turn AI programs away by name in robots.txt; The Next Web and CSG forbid publishing in their terms. They are only in the refusing list.

BBC and DW turn Claude's programs away in robots.txt too. We decided on December 23 to keep both, because the page shows only a headline and a link. No program of ours opens their pages.

To change a row, change it here and in `world_events/data/big_outlets.json`; a test compares the two.

Entries may also cite an organization's own website about an attack that hit it or cut it off. Listed so far: DC Water (dcwater.com). CSG's own site came off on December 23: its terms allow personal use only. No program of ours reads those sites.

| Outlet | Addresses | Terms | Feed read | What they allow | Our reading |
|---|---|---|---|---|---|
| CBC News | cbc.ca | **allowed** | yes | [Terms](https://cbchelp.cbc.ca/hc/en-ca/articles/217732857-How-can-I-use-CBC-audio-video-text-and-photos-): Anyone may link to its articles from their site with the headline and first sentence as the link. Its [feed page](https://www.cbc.ca/rss/) also invites putting a feed in a blog; commercial use needs a license. | Clear for headline and link. Its full terms page came back empty to our reader, so it was not read. |
| TechCrunch | techcrunch.com | **allowed** | yes | [Terms](https://techcrunch.com/rss-terms-of-use/): Showing what the feed holds, unchanged, with TechCrunch named and a link to the article. No ads in it. | Clear for the feeds. Its general terms forbid programs from collecting pages, so only the feeds are read, never older pages. |
| Ukrinform | ukrinform.net | **allowed** | yes | [Terms](https://www.ukrinform.net/info/about_agency.html): Quoting and using its material online, if a link to ukrinform.net stands no lower than the first paragraph. | Clear: each headline is itself the link. |
| RFE/RL | rferl.org | **allowed** | no | [Terms](https://about.rferl.org/use-our-content/): Reuse of its text, credited and linked. Not for sale, ads or training AI. | Clear for a headline and link in an entry. Its feeds stay unread: robots.txt closes `/api/`, where they are. |
| New York Times | nytimes.com | **unclear** | no | [Terms](https://www.nytimes.com/rss): Feeds "for personal use in a news reader or as part of a non-commercial blog". | Contradicts its [terms of service](https://help.nytimes.com/hc/en-us/articles/115014893428-Terms-of-Service), which forbid automated collection and keeping copies; the rule keeps 45 days. |
| BBC News | bbc.com, bbc.co.uk | **unclear** | no | [Terms](https://www.bbc.co.uk/usingthebbc/terms-of-use/): Adding the news feed to a website, with credit, if the feed is not changed. | Picking single headlines out of it may count as changing it. |
| The Record | therecord.media | **unclear** | no | [Terms](https://therecord.media/about): No terms for readers or feeds found; `/terms-of-use` does not exist. | Nothing says yes. The parent company's [terms](https://www.recordedfuture.com/legal/terms-of-use) are about its paid service. |
| CyberScoop | cyberscoop.com | **unclear** | no | [Terms](https://cyberscoop.com/feed/): No terms page found at three addresses tried. | Nothing says yes. |
| SecurityWeek | securityweek.com | **unclear** | no | [Terms](https://www.securityweek.com/feed/): Offers a feed; no terms page found. | Nothing says yes. |
| The Hacker News | thehackernews.com | **unclear** | no | [Terms](https://thehackernews.com/): No terms page found. | Nothing says yes. |
| Krebs on Security | krebsonsecurity.com | **unclear** | no | [Terms](https://krebsonsecurity.com/about/): Nothing about reuse on the page. | Nothing says yes. |
| Help Net Security | helpnetsecurity.com | **unclear** | no | [Terms](https://www.helpnetsecurity.com/about-us/): Only newsletter terms found. | Nothing says yes. |
| NPR | npr.org | **unclear** | no | [Terms](https://www.npr.org/about-npr/179876898/terms-of-use): Feeds for personal, non-commercial purposes, as a search result quotes it. | The terms page refused our reader (403), so it was not read. |
| DW | dw.com | **unclear** | no | [Terms](https://www.dw.com/en/legal-notice/a-63500643): The legal notice says nothing about feeds. | Nothing says yes. |
| PBS News | pbs.org | **unclear** | no | [Terms](https://www.pbs.org/about/about-pbs/terms-of-use/): Bars commercial use; nothing on news feeds. | Not stated for a page like ours. |
| Sky News | news.sky.com | **unclear** | no | [Terms](https://news.sky.com/info/rss): Feeds are offered for feed readers. | The home page refused our reader (403) and no terms were found. |
| Washington Post | washingtonpost.com | **unclear** | no | [Terms](https://www.washingtonpost.com/terms-of-service/): Not read: the page did not answer in time. | Unread is unclear. |
| Wired | wired.com | **unclear** | no | [Terms](https://www.wired.com/about/rss-feeds/): "Click on a feed to add it to your site." | Its owner's [user agreement](https://www.condenast.com/user-agreement) forbids collecting, storing and republishing. |
| Al Jazeera | aljazeera.com | **refused** | no | [Terms](https://www.aljazeera.com/terms-and-conditions/): Personal use only; no bots, no analysis for patterns. | Refused. |
| CNN | cnn.com | **refused** | no | [Terms](https://www.cnn.com/terms): Personal use only; no automated collection. | Refused. Its feed has also been dead since 2023. |
| CBS News | cbsnews.com | **refused** | no | [Terms](https://legal.paramount.com/us/en/cbsi/terms-of-use): No storing in a database, no display elsewhere, no automated collection. | Refused. |
| The Guardian | theguardian.com | **refused** | no | [Terms](https://www.theguardian.com/help/terms-of-service): [Feeds](https://www.theguardian.com/help/feeds) for personal use; no collecting or analysis by a program. | Refused. |
| France 24 | france24.com | **refused** | no | [Terms](https://www.francemm.com/en/legal-notice): No collecting, storing or reproducing without permission. | Refused. |
| BleepingComputer | bleepingcomputer.com | **refused** | no | [Terms](https://www.bleepingcomputer.com/terms-of-use/): No redistribution, and no "unauthorized" linking. | Refused. |
| ABC News | abcnews.go.com, abcnews.com | **refused** | no | [Terms](https://disneytermsofuse.com/english/): Personal use only; no automated access or data sets. | Refused. |
| CNBC, NBC | cnbc.com, nbcnews.com, nbclosangeles.com | **refused** | no | [Terms](https://www.nbcuniversal.com/terms): Content only as part of its own services. | Refused. |
| Euronews | euronews.com | **refused** | no | [Terms](https://www.euronews.com/terms-and-conditions): No use on any other website. | Refused. |
| ABC Australia | abc.net.au | **refused** | no | [Terms](https://www.abc.net.au/conditions.htm): No republishing without written permission. | Refused. |
| Fox News | foxnews.com | **refused** | no | [Terms](https://www.foxnews.com/terms-of-use): "May not be published, broadcast, rewritten, or redistributed." | Refused. |
| Cybersecurity Dive | cybersecuritydive.com | **refused** | no | [Terms](https://www.industrydive.com/terms-of-use/): No deep links, no programs, no publishing. | Refused. |
| Dark Reading | darkreading.com | **refused** | no | [Terms](https://www.darkreading.com/): The site refuses our reader (403). | Refused. |
| Industrial Cyber | industrialcyber.co | **refused** | no | [Terms](https://www.expertmi.com/terms-of-use/): No copying or republishing without written consent. | Refused. |
| Infosecurity Magazine | infosecurity-magazine.com | **refused** | no | [Terms](https://www.infosecurity-magazine.com/terms-and-conditions/): No systematic collecting. | Refused. |
