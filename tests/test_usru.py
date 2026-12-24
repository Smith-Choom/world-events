"""The US and Russia topic, our own guess, and the Congress fixes. Every record here is made up,
except the bill titles, which are Congress.gov's own."""
import datetime as dt
import hashlib
import json
import os
import tempfile
import unittest
from unittest import mock

from helpers import Internet, at, body, feed, read, run

from world_events import checklist, guess, guesslog, render, words
from world_events.sources import congress, said

ENV = {"CONGRESS_API_KEY": "made-up-key"}
HOLE = "cve:CVE-2026-145459"  # listed 2026-12-22 in the saved CISA list
LATER = "2026-12-24T17:00:00Z"

NAMING = (
    "Las Cruces Bataan Memorial Clinic Act",
    "To name the Department of Veterans Affairs community-based outpatient clinic in Lubbock, Texas, as the "
    "\"Lieutenant General Bernie Mittemeyer VA Clinic\".",
    "To name the Department of Veterans Affairs community-based outpatient clinic in San Jose, California, as the "
    "\"Corporal Patrick D. Tillman VA Clinic\".",
    "To designate the community-based outpatient clinic of the Department of Veterans Affairs in Lafayette, "
    "Louisiana, as the \"Rodney C. Hamilton Sr. VA Clinic\".",
    "A bill to extend the authority for modifications to the Second Division Memorial in the District of Columbia.",
    "To name the Department of Veterans Affairs multispecialty clinic in Marietta, Georgia, as the \"Colonel "
    "Michael H. Boyce Department of Veterans Affairs Multispecialty Clinic\".",
    "To name the Department of Veterans Affairs community-based outpatient clinic in Newton, New Jersey, as the "
    "\"Anthony 'Tony' J. Gallopo VA Clinic\".",
    "Captain Paul W. 'Bud' Bucha VA Medical Center Act of 2025",
    "North Platte Canteen Congressional Gold Medal Act",
    "Memorializing Peace Corps Service Act",
)
SECURITY = (
    "VERY Act of 2025", "Eastern Mediterranean Gateway Act", "PARTNER Act",
    "Major Richard Star Take Care of America’s Veterans Act", "PORCUPINE Act",
    "Falun Gong and Victims of Forced Organ Harvesting Protection Act",
    # Real kinds of defense bill that have one of the words and do something else.
    "Medal of Honor Act", "VA Medical Center Facility Transparency Act",
    "To designate the Russian Federation as a state sponsor of terrorism, and for other purposes.",
    "To name the clinic of the Department of Veterans Affairs in Erie, and to improve staffing.",
)


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name

    def go(self, net, now=None, **kw):
        if now:
            run(self.folder, net, now, **kw)
        else:
            run(self.folder, net, **kw)
        return json.loads(read(self.folder, "data.json"))

    def page(self):
        return read(self.folder, "index.html")

    def history(self):
        return json.loads(read(self.folder, "state.json"))["guesses"]


class Checklist(unittest.TestCase):
    def test_it_is_the_tested_checklist_unchanged(self):
        with open(checklist.__file__, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        # Version 4 was changed twice without a new number, and its guesses can no longer be told apart. So: never
        # change a line here. Rules that change get the next number, in guess.py too, and a line of their own.
        rules = {"4": "fb2466002dae2ef7d8f0fd04128b01bdbd1db809e6e6fe5425bbca2ebb65c1c5",
                 "5": "3f8ab85e99f28aadd58381113fe565c1bcd1620281992b856c0fcae348766bcd"}
        self.assertEqual(digest, rules[guess.VERSION])
        self.assertIn("version %s." % guess.VERSION, checklist.__doc__)

    def test_russians_robbed_russian_media_a_town_and_a_claim_taken_back(self):
        for text, country, marked in (
                ("North Korean hackers steal tools from Russian hackers", "RU", False),
                ("Chinese spies hacked Russian hackers for years, report says", "RU", False),
                ("Russian hackers steal files from US defense firm", "US", True),
                ("Russian hackers used tools stolen from Iranian hackers to attack Dutch firms", "NL", True),
                ("CIA hacked into Russian telecom operator, TASS reports", "RU", False),
                ("CIA hacked into Russian power company, Kremlin-backed RT reported", "RU", False),
                ("US hacked into Russian power grid, New York Times reports", "US", True),
                ("FBI seizes servers after hospital in Moscow, Washington, was hacked", "US", False),
                ("FBI seizes servers in Moscow, Washington says", "US", True),
                ("UK says Russian hackers were behind the cyberattack. The government later withdrew the claim.", "GB", False),
                ("Italy says Russian hackers disrupted trains. Police: Russian hackers were not involved.", "IT", False),
                ("Sweden blamed Russia for the sabotage. The prosecutor no longer believes Russia was behind it.", "SE", False),
                ("FBI seized Russian hacking servers, the paper reported. The report was later retracted.", "US", False),
                # Russia's own denial takes nothing back, nor does a sentence about something else
                ("Poland accused Russia of sabotage on its railways. The Kremlin said Russia was not involved.", "PL", True),
                ("Sweden blames Russia for DDoS attack. According to Moscow the claim is false.", "SE", True),
                ("UK blames Russia for cyberattack. An earlier claim about China was withdrawn.", "GB", True),
                ("Russian state hackers breached election systems. There is no evidence that Russia changed any votes.", "US", True)):
            d = checklist.decide({"kind": "outage", "text": text, "countries": [country], "sources": 1})
            self.assertEqual(d["step"] in ("Possible", "Likely"), marked, text)

    def test_who_acted_and_who_was_hit_are_not_mixed_up(self):
        for text, country, step, rule in (
                ("Russian hackers shut down US water utility", "US", "Likely", 5),
                ("US says Russian hackers disrupted water systems in Texas", "US", "Likely", 5),
                ("FBI: Russian hackers took down hospital network", "US", "Likely", 5),
                ("Russian cyberattack disrupts US pipeline", "US", "Likely", 5),
                ("US court systems disrupted by cyberattack, Russia suspected", "US", "Cannot tell", 12),
                ("US flights to Moscow disrupted by storm", "US", "Very unlikely", 2),
                ("Russia was hacked, officials said", "RU", "Cannot tell", 12),
                ("Russia targeted by cyberattack", "RU", "Cannot tell", 12),
                ("Russia hacked the ministry, Berlin says", "DE", "Likely", 5),
                ("FBI takes down botnet run by Russia's GRU", "US", "Likely", 11),
                ("Russian botnet disrupted by the FBI", "US", "Likely", 11)):
            d = checklist.decide({"kind": "outage", "text": text, "countries": [country], "sources": 1})
            self.assertEqual((d["step"], d["rule"]), (step, rule), text)

    def test_false_likely_traps_and_real_attributions(self):
        for text, country, step, rule in (
                ("Russian government websites knocked offline by DDoS attack", "RU", "Cannot tell", 12),
                ("Russian cybersecurity firm Kaspersky warns of wiper malware targeting European banks", "RU", "Cannot tell", 12),
                ("Chinese state hackers breach Russian government ministries in cyberattack", "RU", "Unlikely", 4),
                ("Power grid disrupted in the US amid fears of Russian cyber threats", "US", "Very unlikely", 2),
                ("DDoS wave hits US targets ahead of Russia summit", "US", "Cannot tell", 12),
                ("Cyberattack on German airport was not linked to Russia, police say", "DE", "Cannot tell", 9),
                ("Officials deny Russian hackers caused hospital cyberattack", "US", "Cannot tell", 9),
                ("FBI did not take down Russian darknet forum, agency says", "US", "Cannot tell", 9),
                ("No evidence U.S. Cyber Command disrupted Russian power grid", "RU", "Cannot tell", 9),
                ("Moscow accuses US of cyber campaign against Russian banks", "RU", "Cannot tell", 9),
                ("Kremlin claims CIA hacked into Russian telecom operator", "RU", "Cannot tell", 12),
                ("US may seize domains used by Russian hackers ahead of vote, officials say", "US", "Possible", 5),
                ("Pentagon weighs whether US Cyber Command could take down Russian troll farm", "US", "Cannot tell", 9),
                ("Financial Stability Board (FSB) warns of cyberattack risks to global banks", "US", "Cannot tell", 12),
                ("Cyberattack disrupts check-in systems at Sao Paulo GRU airport", "BR", "Unlikely", 6),
                ("FBI disrupts fraud network in Moscow, Idaho", "US", "Cannot tell", 9),
                ("Hospital network shut down in US city, Russian hackers blamed", "US", "Likely", 5),
                ("FBI takes down Russian botnet", "US", "Likely", 11),
                ("Germany blames Russia for cyberattack on air traffic control", "DE", "Likely", 5),
                ("Russian military intelligence hackers hit Polish rail operator", "PL", "Likely", 5),
                ("Russian state hackers breached Microsoft email accounts", "US", "Likely", 5),
                ("US seizes domains used by Russian hackers", "US", "Likely", 11),
                ("Kremlin-linked group behind wiper attack on Danish water plant", "DK", "Likely", 5)):
            d = checklist.decide({"kind": "outage", "text": text, "countries": [country], "sources": 1})
            self.assertEqual((d["step"], d["rule"]), (step, rule), text)

    def test_the_score_list_keeps_the_first_answers(self):
        rows = guess.cases()
        marked = [r for r in rows if r["said"] in ("Possible", "Likely")]
        self.assertEqual(len(rows), 33)
        self.assertEqual((sum(r["russia"] for r in rows), sum(r["russia"] for r in marked)), (13, 6))
        self.assertEqual((sum(not r["russia"] for r in rows), sum(not r["russia"] for r in marked)), (20, 6))


class Guesses(Folder):
    def test_every_alert_has_a_box_and_headlines_have_none(self):
        data = self.go(Internet())
        page = self.page()
        self.assertEqual(len(data["guesses"]), len(self.history()))
        boxes = page.count('class="guess"')
        self.assertGreater(boxes, 3)
        self.assertNotIn("Russia did this", page)
        military = page.split('id="military-all"')[1].split("</section>")[0]
        self.assertNotIn('class="guess"', military)

    def test_every_guess_says_it_is_a_guess(self):
        self.go(Internet())
        for part in self.page().split('class="guess"')[1:]:
            box = part.split("</dl>")[0]
            if 'data-step="statement"' not in box[:40]:
                self.assertIn("<strong>Our guess: ", box)
            self.assertLess(box.index("Nobody has confirmed it."), box.index("<summary>Why we guess this</summary>"))
            self.assertIn("Made by asking the same list of questions every time. Nobody has confirmed it.", box)

    def test_a_statement_that_arrives_after_a_guess_replaces_it_and_both_are_kept(self):
        net = Internet()
        self.go(net)
        first = self.history()[HOLE]["f"]
        net.said["cisaadv"] = feed(("Russian State Actors Exploit New Hole", "https://www.cisa.gov/news-events/new",
                                    "Wed, 23 Dec 2026 12:00:00 GMT",
                                    "Russian state-sponsored actors exploit CVE-2026-145459 on routers."))
        row = {"who": "CISA and partners", "date": "2026-12-23", "link": "https://www.cisa.gov/news-events/new",
               "quote": "Russian state-sponsored actors exploit CVE-2026-145459 on routers.", "says": "russia", "used": True}
        with mock.patch.object(guess, "confirmed", lambda log: {HOLE[4:]: row}):
            data = self.go(net, LATER)
        self.assertEqual(data["guesses"][HOLE]["statement"]["says"], "russia")
        kept = self.history()[HOLE]
        self.assertEqual(kept["f"], first)
        self.assertEqual(kept["o"]["link"], "https://www.cisa.gov/news-events/new")
        self.assertIn("https://www.cisa.gov/news-events/new", self.page())

    def test_a_statement_entered_by_hand_replaces_the_guess(self):
        row = {"who": "UK government", "date": "2026-12-23", "link": "https://www.gov.uk/government/news/x",
               "quote": "A made-up statement.", "says": "russia"}
        with mock.patch.object(guess, "hand_statements", lambda: {HOLE: row}):
            data = self.go(Internet())
        self.assertEqual(data["guesses"][HOLE]["statement"], row)
        self.assertIn("A made-up statement.", self.page())
        self.assertNotIn("o", self.history().get(HOLE, {}))  # nothing was guessed first, so it is no score

    def test_changed_facts_keep_the_first_guess_and_the_latest(self):
        def line(step, rule):
            return {"step": step, "rule": rule, "words": ""}
        history, names = {}, {"a": "An alert"}
        for day, g in ((1, line("Unlikely", 8)), (2, line("Cannot tell", 3)), (3, line("Likely", 2))):
            guess.record(history, {"a": g}, names, at("2026-12-%02dT12:00:00Z" % day))
        self.assertEqual(history["a"]["f"][:3], ["2026-12-01", "Unlikely", 8])
        self.assertEqual(history["a"]["l"][:3], ["2026-12-03", "Likely", 2])

    def test_an_answer_made_with_older_rules_is_marked(self):
        said = {"who": "A court", "date": "2026-12-30", "link": "https://example.com/x", "quote": "It was them.", "says": "russia"}
        old = lambda: {"n": "An alert", "v": "3", "f": ["2026-12-01", "Possible", 6, ""]}
        new = {"step": "Cannot tell", "rule": 12, "words": ""}
        history = {"same": dict(old(), o=said), "changed": old()}
        guess.record(history, {"changed": new, "fresh": new}, {}, at("2026-12-24T12:00:00Z"))
        self.assertEqual((history["changed"]["v"], history["changed"]["b"]), (guess.VERSION, "3"))
        self.assertNotIn("b", history["fresh"])
        history = guess.clean_history(json.loads(json.dumps(history)))
        history = guesslog.merge({"changed": old()}, history)
        self.assertEqual(history["changed"]["b"], "3")
        for row in history.values():
            row["o"] = said
        rows = guess.made(history)
        self.assertEqual(sorted(r["older"] for r in rows), [False, True, True])

    def test_guesses_are_counted_apart_by_the_rules_that_made_them(self):
        line = ["2026-12-01", "Possible", 6, ""]
        history = {"old": {"n": "a", "v": "3", "f": line}, "old, changed later": {"n": "b", "v": guess.VERSION, "b": "3", "f": line},
                   "new": {"n": "c", "v": guess.VERSION, "f": line}}
        self.assertEqual(guess.tally(history), {"new": 1, "old": 2})
        self.assertEqual(guess.tally({}), {"new": 0, "old": 0})
        with tempfile.TemporaryDirectory() as folder:
            run(folder, Internet())
            data = json.loads(read(folder, "data.json"))
            kept = json.loads(read(folder, "state.json"))["guesses"]
        self.assertEqual(data["usru"]["tally"], {"new": len(kept), "old": 0})  # a run counts what it keeps
        data["usru"]["tally"] = {"new": 6, "old": 56}
        shown = str(render.Page(data).score())
        self.assertIn(words.T["score.count.new"].format(n=6), shown)
        self.assertIn(words.T["score.count.old"].format(n=56), shown)
        data["usru"]["tally"] = {"new": 0, "old": 63}
        self.assertIn(words.T["score.count.none"], str(render.Page(data).score()))
        del data["usru"]["tally"]  # published before this was counted
        self.assertNotIn("First guesses made with", str(render.Page(data).score()))

    def test_a_lost_or_damaged_record_starts_again(self):
        net = Internet()
        self.go(net)
        path = os.path.join(self.folder, "state.json")
        for damage in ("gone", "nonsense"):
            with self.subTest(damage):
                if damage == "gone":
                    os.remove(path)
                else:
                    saved = json.loads(read(self.folder, "state.json"))
                    saved["guesses"] = {"x": {"f": "no"}, "y": 3}
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(saved, f)
                data = self.go(net, LATER)
                self.assertEqual(set(self.history()), set(data["guesses"]))

    def test_the_monthly_copy_never_replaces_a_first_guess(self):
        net = Internet()
        self.go(net)
        state_file, copy = os.path.join(self.folder, "state.json"), os.path.join(self.folder, "out", "guesses.json")
        guesslog.main(state_file, copy)
        kept = json.loads(read(self.folder, "guesses.json"))
        self.assertEqual(kept, self.history())
        later = {HOLE: {"n": "x", "v": "3", "f": ["2027-01-05", "Likely", 2, ""]}}
        merged = guesslog.merge(kept, later)
        self.assertEqual(merged[HOLE]["f"], kept[HOLE]["f"])
        self.assertEqual(merged[HOLE]["l"][:2], ["2027-01-05", "Likely"])
        os.remove(state_file)
        guesslog.main(state_file, copy)  # a lost state file leaves the copy alone
        self.assertEqual(json.loads(read(self.folder, "guesses.json")), kept)

    def test_a_bill_whose_official_title_names_russia_shows_those_words(self):
        event = {"title": "PARTNER Act", "link": "https://www.congress.gov/x",
                 "bill": {"official": "A bill to impose sanctions on the Russian Federation."}}
        g = guess._paper(event)
        self.assertEqual(g["step"], "Official statement")
        self.assertEqual(g["title"], event["bill"]["official"])


class Statements(Folder):
    def test_a_source_that_fails_is_named_and_the_rest_still_work(self):
        net = Internet()
        net.broken["doj"] = "403"
        data = self.go(net)
        self.assertEqual([u["name"] for u in data["usru"]["unread"]], ["doj"])
        self.assertTrue(data["usru"]["statements"])
        self.assertIn("US Justice Department", self.page())

    def test_a_source_that_goes_quiet_is_marked_stale_and_keeps_what_it_had(self):
        net = Internet()
        self.go(net)
        net.broken["ukgov"] = "timeout"
        data = self.go(net, "2026-12-27T17:00:00Z")
        status = {s["name"]: s for s in data["sources"]}["ukgov"]
        self.assertTrue(status["stale"])
        self.assertTrue(status["last_success"].startswith("2026-12-23"))
        self.assertIn("ukgov", [u["name"] for u in data["usru"]["unread"]])
        self.assertIn("ukgov", {s["name"] for s in data["sources"]})
        self.assertTrue([s for s in data["usru"]["statements"] if s["who"] == "UK government"])

    def test_a_company_is_never_listed_as_a_government(self):
        data = self.go(Internet())
        sides = {s["who"]: s["side"] for s in data["usru"]["statements"]}
        for name in ("Microsoft", "Google", "ESET"):
            self.assertEqual(sides[name], "company")

    def test_a_feed_that_declares_a_document_type_is_refused(self):
        net = Internet()
        net.said["eset"] = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "b">]><rss><channel/></rss>'
        data = self.go(net)
        self.assertIn("document type", {s["name"]: s for s in data["sources"]}["eset"]["error"])

    def test_the_fighting_in_ukraine_is_not_this_topic(self):
        self.assertIsNone(said.government("Aid for Ukraine", "Russian jamming hit Ukrainian drones near Kyiv."))


def made_up(bills):
    """A pretend Congress with these titles as security bills, newest first."""
    net = Internet()
    net.congress = {"bills": [], "details": {}}
    for number, title in enumerate(bills, 1):
        net.congress["bills"].append({
            "type": "HR", "number": str(number), "title": title, "congress": 119,
            "latestAction": {"actionDate": "2026-12-22", "text": "Presented to President."}})
        net.congress["details"]["hr_%d" % number] = {"policyArea": {"name": "Armed Forces and National Security"}}
    return net


class Congress(Folder):
    def washington(self):
        return self.page().split('data-open="washington"')[1].split("</a>")[0]

    def test_names_for_clinics_and_medals_are_told_from_security_bills(self):
        for title in NAMING:
            self.assertTrue(congress.naming(title), title)
        for title in SECURITY:
            self.assertFalse(congress.naming(title), title)

    def test_naming_bills_are_left_out_counted_and_open_below(self):
        self.go(made_up(NAMING[:2] + SECURITY[:1]), env=ENV)
        page = self.page()
        self.assertIn("2 bills that only name a building or honor someone are left out of this list", page)
        self.assertIn("Las Cruces Bataan Memorial Clinic Act", page)
        self.assertIn("1 bill", self.washington())

    def test_the_row_says_what_happened_to_the_bills(self):
        for n, words in ((1, "1 security bill went to the President"), (6, "6 security bills went to the President")):
            with self.subTest(n), tempfile.TemporaryDirectory() as folder:
                run(folder, made_up(SECURITY[:n]), env=ENV)
                self.assertIn(words, read(folder, "index.html").split('data-open="washington"')[1].split("</a>")[0])

    def test_the_official_title_is_asked_for_once_and_shown_word_for_word(self):
        net = made_up(("VERY Act of 2025", "PARTNER Act"))
        net.titles["hr_1"] = "To require a study of veterans, and for other purposes."
        self.go(net, env=ENV)
        self.assertIn("Official title: “To require a study of veterans, and for other purposes.”", self.page())
        self.assertNotIn("Official title: “PARTNER", self.page())  # none is shown where Congress gave none
        before = sum("/titles" in url for url, _ in net.asked)
        self.go(net, LATER, env=ENV)
        self.assertEqual((before, sum("/titles" in url for url, _ in net.asked)), (2, 2))
        self.assertIn("Official title: “To require a study", self.page())
        for url, headers in net.asked:
            self.assertNotIn("made-up-key", url)


if __name__ == "__main__":
    unittest.main()
