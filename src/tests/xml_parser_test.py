import xml_parser
import textwrap
import os
import sys
import unittest


ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)


EXAMPLE_XML = textwrap.dedent(
    """\
    <?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:wfw="http://wellformedweb.org/CommentAPI/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:sy="http://purl.org/rss/1.0/modules/syndication/" xmlns:slash="http://purl.org/rss/1.0/modules/slash/">
      <channel>
        <title>careers</title>
        <description>careers</description>
        <link>https://example.avature.net/careers</link>
        <atom:link href="https://example.avature.net/careers/SearchJobs/feed/" rel="self" type="application/rss+xml"/>
        <item>
          <title><![CDATA[Staff Physician - Venice Family Clinic - Inglewood]]></title>
          <description><![CDATA[ - 6172]]></description>
          <guid isPermaLink="true">https://example.avature.net/careers/JobDetail/Staff-Physician-Venice-Family-Clinic-Inglewood/6153</guid>
          <link>https://example.avature.net/careers/JobDetail/Staff-Physician-Venice-Family-Clinic-Inglewood/6153</link>
          <pubDate>Thu, 11 May 2023 00:00:00 +0000</pubDate>
        </item>
        <item>
          <title><![CDATA[Attending Physician- Staff Anesthesiologist, Westwood]]></title>
          <description><![CDATA[ - 26192]]></description>
          <guid isPermaLink="true">https://example.avature.net/careers/JobDetail/Attending-Physician-Staff-Anesthesiologist-Westwood/26278</guid>
          <link>https://example.avature.net/careers/JobDetail/Attending-Physician-Staff-Anesthesiologist-Westwood/26278</link>
          <pubDate>Tue, 25 Jul 2023 00:00:00 +0000</pubDate>
        </item>
        <lastBuildDate>Mon, 23 Sep 2024 00:00:00 +0000</lastBuildDate>
      </channel>
    </rss>
    """
)


class TestXmlParser(unittest.TestCase):
    def setUp(self):
        self.xml = EXAMPLE_XML
        self.domain = "example.avature.net"

    def test_parse_xml_feed(self):
        items, channel = xml_parser.parse_xml_feed(self.xml)
        self.assertIsInstance(items, list)
        self.assertEqual(len(items), 2)
        self.assertEqual(channel.get("title"), "careers")
        self.assertEqual(channel.get("description"), "careers")
        self.assertEqual(channel.get("link"),
                         "https://example.avature.net/careers")
        self.assertEqual(
            channel.get("lastBuildDate"), "Mon, 23 Sep 2024 00:00:00 +0000"
        )

    def test_parse_job_from_item(self):
        items, _ = xml_parser.parse_xml_feed(self.xml)
        job = xml_parser.parse_job_from_item(self.domain, items[0])
        self.assertIsNotNone(job)
        self.assertEqual(job["domain"], self.domain)
        self.assertEqual(job["job_id"], 6153)
        self.assertEqual(
            job["job_url"],
            "https://example.avature.net/careers/JobDetail/Staff-Physician-Venice-Family-Clinic-Inglewood/6153",
        )
        self.assertEqual(
            job["title"], "Staff Physician - Venice Family Clinic - Inglewood"
        )
        self.assertEqual(job["xml_feed_description"], "- 6172")
        self.assertEqual(job["pub_date"], "Thu, 11 May 2023 00:00:00 +0000")

    def test_parse_jobs_from_response(self):
        jobs = xml_parser.parse_jobs_from_response(self.domain, self.xml)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["domain"], self.domain)
        self.assertEqual(jobs[0]["job_id"], 6153)
        self.assertEqual(
            jobs[0]["job_url"],
            "https://example.avature.net/careers/JobDetail/Staff-Physician-Venice-Family-Clinic-Inglewood/6153",
        )
        self.assertEqual(
            jobs[0]["title"], "Staff Physician - Venice Family Clinic - Inglewood"
        )
        self.assertEqual(jobs[0]["xml_feed_description"], "- 6172")
        self.assertEqual(jobs[0]["pub_date"],
                         "Thu, 11 May 2023 00:00:00 +0000")
        self.assertEqual(jobs[1]["domain"], self.domain)
        self.assertEqual(jobs[1]["job_id"], 26278)
        self.assertEqual(
            jobs[1]["job_url"],
            "https://example.avature.net/careers/JobDetail/Attending-Physician-Staff-Anesthesiologist-Westwood/26278",
        )
        self.assertEqual(
            jobs[1]["title"], "Attending Physician- Staff Anesthesiologist, Westwood"
        )
        self.assertEqual(jobs[1]["xml_feed_description"], "- 26192")
        self.assertEqual(jobs[1]["pub_date"],
                         "Tue, 25 Jul 2023 00:00:00 +0000")

    def test_helpers(self):
        jobs = xml_parser.parse_jobs_from_response(self.domain, self.xml)
        urls = xml_parser.get_job_detail_urls(jobs)
        ids = xml_parser.get_vacancy_ids_from_xml_items(jobs)
        self.assertEqual(
            urls,
            [
                "https://example.avature.net/careers/JobDetail/Staff-Physician-Venice-Family-Clinic-Inglewood/6153",
                "https://example.avature.net/careers/JobDetail/Attending-Physician-Staff-Anesthesiologist-Westwood/26278",
            ],
        )
        self.assertEqual(ids, [6153, 26278])


if __name__ == "__main__":
    unittest.main()
