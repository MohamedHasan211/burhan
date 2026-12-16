"""The window's server, called the way the page calls it.

Every endpoint the page uses is exercised here over real HTTP, with a real token,
in a temporary data folder: the page can only be as honest as the answers it gets.
"""
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

import burhan_ui


class Window(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="burhan-ui-")
        self.data = os.path.join(self.home, "burhan.json")
        os.environ["BURHAN_HOME"] = self.home
        self.httpd, self.url = burhan_ui.make_server(0, self.data)
        self.base = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.token = self.url.split("k=")[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.home, ignore_errors=True)

    # ------------------------------------------------------------ helpers
    def get(self, path, token=True, headers=None):
        sep = "&" if "?" in path else "?"
        url = self.base + path + ((sep + "k=" + self.token) if token else "")
        request = urllib.request.Request(url, headers=headers or {})
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.read().decode("utf-8")

    def post(self, path, payload, token=True, headers=None):
        sep = "&" if "?" in path else "?"
        url = self.base + path + ((sep + "k=" + self.token) if token else "")
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=body, method="POST",
                                         headers={"Content-Type": "application/json",
                                                  **(headers or {})})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def seed(self, days=10):
        for i in range(days):
            status, _ = self.post("/api/add", {
                "date": "2026-12-%02d" % (i + 1),
                "platform": "tiktok" if i % 3 else "facebook",
                "values": {"reach": 1800 + i * 90, "likes": 36 + i * 3,
                           "sessions": 120 + i * 5, "bookings": 4 + i % 3}})
            self.assertEqual(status, 200)

    # -------------------------------------------------------------- tests
    def test_the_page_needs_the_token(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.get("/", token=False)
        self.assertEqual(caught.exception.code, 403)

    def test_another_site_cannot_drive_it(self):
        status, body = self.post("/api/add", {"values": {"reach": 1}},
                                 headers={"Origin": "https://example.com"})
        self.assertEqual(status, 403)

    def test_the_page_is_one_file_with_nothing_to_download(self):
        status, html = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("Burhan", html)
        self.assertNotIn("http://", html.replace("http://127.0.0.1", ""))
        self.assertNotIn("https://", html)

    def test_state_reports_metrics_in_registry_order(self):
        self.seed(4)
        status, body = self.get("/api/state")
        self.assertEqual(status, 200)
        state = json.loads(body)
        self.assertTrue(state["version"])
        keys = [m["key"] for m in state["metrics"]]
        self.assertEqual(keys[:2], ["reach", "likes"], keys)
        self.assertEqual(len(state["records"]), 4)

    def test_add_and_delete(self):
        status, body = self.post("/api/add", {"date": "2026-12-01", "platform": "tiktok",
                                              "values": {"reach": 2200}})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        state = json.loads(self.get("/api/state")[1])
        self.assertEqual(len(state["records"]), 1)
        row_id = state["records"][0]["id"]
        self.assertEqual(self.post("/api/delete", {"id": row_id})[0], 200)
        state = json.loads(self.get("/api/state")[1])
        self.assertEqual(len(state["records"]), 0)

    def test_a_bad_date_is_refused_with_words(self):
        status, body = self.post("/api/add", {"date": "01/12/2026", "values": {"reach": 5}})
        self.assertEqual(status, 400)
        self.assertIn("YYYY-MM-DD", body["error"])

    def test_a_bad_number_is_refused_with_words(self):
        status, body = self.post("/api/add", {"date": "2026-12-01",
                                              "values": {"reach": "lots"}})
        self.assertEqual(status, 400)
        self.assertIn("not a number", body["error"])

    def test_judgments_come_with_every_calculation_they_mention(self):
        self.seed(12)
        status, body = self.get("/api/judge?metric=reach")
        self.assertEqual(status, 200)
        judged = json.loads(body)
        cards = [card for group in judged["groups"] for card in group["cards"]]
        cards += judged["comparisons"]
        self.assertGreaterEqual(len(cards), 4)
        for card in cards:
            for calc_id in card["calcs"]:
                self.assertIn(calc_id, judged["calcs"])
            for mentioned in re.findall(r'data-c="(c\d+)"', card["detail"]):
                self.assertIn(mentioned, judged["calcs"],
                              "the card mentions %s but sends no calculation for it" % mentioned)

    def test_no_card_is_drawn_across_two_platforms(self):
        self.seed(12)
        judged = json.loads(self.get("/api/judge?metric=reach")[1])
        self.assertEqual(len(judged["groups"]), 2, [g["platform"] for g in judged["groups"]])
        for group in judged["groups"]:
            for card in group["cards"]:
                self.assertNotIn("Across", card["headline"])
        trends = [c for g in judged["groups"] for c in g["cards"] if c["title"] == "Trend"]
        self.assertTrue(trends)
        self.assertTrue(judged["comparisons"], "the platforms are never compared")

    def test_a_small_platform_is_never_given_a_borrowed_trend(self):
        for i in range(9):
            self.post("/api/add", {"date": "2026-12-%02d" % (i + 1), "platform": "tiktok",
                                   "values": {"reach": 1800 + i * 120}})
        for i in range(4):
            self.post("/api/add", {"date": "2026-12-%02d" % (i + 1), "platform": "facebook",
                                   "values": {"reach": 1600 + i * 10}})
        judged = json.loads(self.get("/api/judge?metric=reach")[1])
        small = [g for g in judged["groups"] if g["platform"] == "facebook"][0]
        trend = [c for c in small["cards"] if c["title"] == "Trend"][0]
        self.assertEqual(trend["state"], "impossible", trend["headline"])
        self.assertIn("cannot decide", trend["headline"])

    def test_judging_one_platform_leaves_the_other_out(self):
        self.seed(12)
        judged = json.loads(self.get("/api/judge?metric=reach&platform=facebook")[1])
        counts = [c for c in judged["calcs"].values() if c["label"] == "Records used"]
        self.assertTrue(counts, judged["calcs"].keys())
        self.assertEqual(counts[0]["value"], 4)

    def test_settings_are_saved_and_used(self):
        status, body = self.post("/api/settings", {"alpha": 0.01, "power": 0.9})
        self.assertEqual(status, 200)
        self.assertEqual(body["settings"]["alpha"], 0.01)
        state = json.loads(self.get("/api/state")[1])
        self.assertEqual(state["settings"]["alpha"], 0.01)
        status, body = self.post("/api/settings", {"alpha": 5})
        self.assertEqual(status, 400)
        self.assertIn("between 0 and 1", body["error"])

    def test_a_pasted_csv_is_read_once(self):
        csv_text = "date,platform,reach,likes\n2026-12-01,tiktok,2200,40\n2026-12-02,tiktok,2300,44\n"
        status, body = self.post("/api/import", {"csv": csv_text})
        self.assertEqual(status, 200)
        self.assertEqual(body["added"], 2)
        status, body = self.post("/api/import", {"csv": csv_text})
        self.assertEqual(status, 200)
        self.assertTrue(body.get("skipped"))
        state = json.loads(self.get("/api/state")[1])
        self.assertEqual(len(state["records"]), 2)
        self.assertTrue(any("sha256" in r["source"] for r in state["records"]))

    def test_the_report_is_built_and_served(self):
        self.seed(6)
        status, body = self.post("/api/report", {})
        self.assertEqual(status, 200)
        self.assertTrue(os.path.isfile(body["path"]))
        status, html = self.get("/report")
        self.assertEqual(status, 200)
        self.assertIn("Every calculation on this page", html)
        self.assertNotIn("carry no calculation", html)

    def test_the_window_report_carries_the_rates_and_no_finance_it_was_not_given(self):
        """His records here carry every count the rates need, and no money at all.

        The report he reaches from the window has to carry the rates those records can
        support, and it must not invent a revenue ratio or a cost ratio for records that
        have neither: a rate is computed only when every part of it is present.
        """
        for i in range(6):
            status, _ = self.post("/api/add", {
                "date": "2026-12-%02d" % (i + 1), "platform": "tiktok",
                "values": {"reach": 1800 + i * 90, "likes": 36 + i * 3, "comments": 5,
                           "shares": 3, "saves": 9 + i, "followers": 1500 + i * 20,
                           "sessions": 120 + i * 5, "bookings": 4 + i % 3}})
            self.assertEqual(status, 200)
        status, body = self.post("/api/report", {})
        self.assertEqual(status, 200)
        html = self.get("/report")[1]
        text = re.sub(r"<[^>]+>", " ", html)
        for label in ("Engagement rate", "Save rate", "Share rate", "Reach per follower",
                      "Booking rate"):
            self.assertIn(label, text, "the window's report is missing %s" % label)
        # The two money rates are named only to say they cannot be computed: no record
        # carries revenue or spend, so neither rate gets a number, and no input is asked
        # for. That is the difference between naming a missing part and requiring it.
        for label in ("Revenue per booking", "Cost per booking"):
            self.assertIn("No record carries both parts of %s" % label, text)
        self.assertNotIn("EGP", text)
        self.assertNotIn("pooled", text.split("Revenue per booking")[1][:200])

    def test_the_update_endpoint_answers_without_touching_anything(self):
        folder = tempfile.mkdtemp(prefix="burhan-ui-update-")
        try:
            import burhan_update
            os.environ["BURHAN_UPDATE_BASE"] = folder
            with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fh:
                json.dump({"version": "0.0.1", "files": {}}, fh)
            status, body = self.post("/api/update", {"apply": False})
            self.assertEqual(status, 200)
            self.assertFalse(body["newer"])
        finally:
            os.environ.pop("BURHAN_UPDATE_BASE", None)
            shutil.rmtree(folder, ignore_errors=True)

    def test_a_request_for_another_host_name_is_refused(self):
        """A page can point its own name at 127.0.0.1; only the two names this window
        is opened under are answered."""
        request = urllib.request.Request(self.base + "/api/state?k=" + self.token,
                                         headers={"Host": "evil.example.com"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=10)
        self.assertEqual(caught.exception.code, 403)

    def test_the_page_cannot_be_framed_or_referred_from(self):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        conn.request("GET", "/?k=" + self.token)
        response = conn.getresponse()
        response.read()
        self.assertEqual(response.getheader("X-Frame-Options"), "DENY")
        self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
        self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
        conn.close()

    def test_an_enormous_body_is_refused_before_it_is_read(self):
        """The declared length is checked first, so the server never buffers three
        megabytes to find out it did not want them."""
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        conn.putrequest("POST", "/api/add?k=" + self.token)
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(3 * 1024 * 1024))
        conn.endheaders()
        conn.send(b'{"values": {"reach": 1}}')
        response = conn.getresponse()
        body = json.loads(response.read().decode("utf-8"))
        self.assertEqual(response.status, 400)
        self.assertIn("too large", body["error"])
        conn.close()

    def test_a_metric_name_that_is_a_paragraph_is_refused(self):
        status, body = self.post("/api/add", {"date": "2026-12-01",
                                              "values": {"x" * 200: 5}})
        self.assertEqual(status, 400)
        self.assertIn("short word", body["error"])

    def test_his_text_is_shown_as_text_and_never_as_markup(self):
        self.post("/api/add", {"date": "2026-12-01", "platform": "<b>bold</b>",
                               "values": {"reach": 2200}})
        state = json.loads(self.get("/api/state")[1])
        self.assertEqual(state["records"][0]["platform"], "<b>bold</b>")
        # the page escapes it; the served state must never carry a rendered tag
        html = self.get("/")[1]
        self.assertIn("esc(", html)

    def test_quit_answers(self):
        status, body = self.post("/api/quit", {})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])


if __name__ == "__main__":
    unittest.main()
