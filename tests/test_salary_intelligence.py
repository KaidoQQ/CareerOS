from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from job_studio import core, filter_review, outreach
from job_studio.salary_intelligence import parse
from job_studio.career_intelligence import overview


class PayTests(unittest.TestCase):
    def test_formats(self):
        for text, expected in [
            ("80,50 PLN/h netto B2B", ("PLN","hour","net","B2B","80.50","80.50")),
            ("USD 100,000 - USD 140,000 per year gross", ("USD","year","gross","unknown","100000","140000")),
            ("10 000–14 000 zł miesięcznie brutto UoP", ("PLN","month","gross","UoP","10000","14000")),
            ("€60K–€80K annually", ("EUR","year","unknown","unknown","60000","80000")),
            ("500 GBP/day", ("GBP","day","unknown","unknown","500","500")),
        ]:
            with self.subTest(text=text):
                self.assertEqual(parse(text), ("usable", (*expected[:4], *map(Decimal,expected[4:]))))

    def test_localized_amounts(self):
        for value, expected in (("USD $100,000/year",100000),
                                ("1.200,50 EUR/month",1200.5),
                                ("PLN 12000 B2B netto + VAT / month",12000)):
            self.assertEqual(parse(value)[1][4],Decimal(str(expected)))

    def test_ambiguous_values(self):
        for text in ("≥500 USD MONTH", "≤90 EUR HOUR", "USD 90-70 YEAR", "$100K/year",
                     "6000 PLN", "70 per hour", "20 EUR or 50 USD per hour", "5 EUR hour month",
                     "30 PLN/hour gross net", "B2B 4000 PLN/month UoP", "0 USD YEAR", "30-50K USD YEAR"):
            with self.subTest(text=text):
                self.assertEqual(parse(text), ("unclear",None))
        for text in (None, "", "B2B", "competitive"):
            self.assertEqual(parse(text), ("missing",None))


class SalaryIntegration(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(core, "DATA", Path(path)))
        self.enterContext(patch.object(core, "read_settings", return_value={}))
        filter_review.save_profile(1, {"name":"React only", "keywords":"react"}, create=True)

    def put(self, i, salary, company="Acme", title="Junior Developer"):
        return core.put(dict(title=title, company=company, location="Remote", work_mode="remote",
                             url=f"https://justjoin.it/job-offer/sample-{i}", description="SQL",
                             source="Board", salary=salary))

    def test_distribution_and_recollection(self):
        for i, amount in enumerate(["100-300 USD YEAR","400 USD YEAR","600 USD YEAR",
                                    "800 USD YEAR",None,"≥900 USD YEAR"]):
            self.put(i,amount)
        self.assertFalse(self.put(0, "100-300 USD YEAR"))
        self.assertNotIn("salaries",overview(1))
        data = overview(1,salaries="all")["salaries"]
        self.assertEqual((data["count"],data["disclosed"],data["usable"],data["unclear"]), (6,5,4,1))
        self.assertEqual(data["sources"],[("Board",6)])
        group, = data["groups"]
        self.assertEqual([group[k] for k in ("low","q1","median","q3","high")], [100,350,500,650,800])
        self.assertFalse(self.put(3, "1000 USD YEAR"))
        self.assertEqual(overview(1,salaries="all")["salaries"]["groups"][0]["high"],1000)

    def test_units_and_profiles(self):
        for i, value in enumerate(["60 PLN HOUR","60 PLN MONTH","60 EUR HOUR",
                                   "60 PLN HOUR gross","60 PLN HOUR net","60 PLN HOUR net B2B"]):
            self.put(i,value)
        self.assertEqual(len(overview(1,salaries="all")["salaries"]["groups"]),6)
        self.assertEqual(overview(2,salaries="company")["salaries"]["count"],0)
        self.put(8, {"currency":"USD","value":{"value":75,"unitText":"HOUR"}}, "Other","Senior React")
        group, = overview(2,salaries="level")["salaries"]["groups"]
        self.assertEqual((group["segment"],group["median"]),("senior",75))
        with self.assertRaises(ValueError):
            overview(1,salaries="unauthorized")

    def test_separate_pages(self):
        for i in range(19):
            self.put(i, "7000 PLN MONTH", f"Company {i:02}")
        def load(**pages):
            return overview(1,salaries="company",pay_pages=pages)["salaries"]
        self.assertEqual(len(load()["groups"]),8)
        second = load(employers=8)
        self.assertEqual(second["employers"][0]["name"],"Company 08")
        self.assertEqual(second["groups"][0]["segment"],"Company 00")
        self.assertEqual(second["pages"]["groups"]["total"],19)
        self.assertEqual(len(load(groups=16)["groups"]),3)
        self.assertEqual(load(employers=496)["pages"]["employers"]["offset"],16)
        for value in (True,-1,1,500,"8"):
            with self.assertRaises(ValueError):
                load(employers=value)

    def test_employers_and_linked_identity(self):
        self.put(1,"7000 PLN MONTH","Acme")
        self.put(2,None," ACME ")
        self.put(3,"1000 PLN MONTH","Unknown")
        rows=overview(1, salaries="company")["salaries"]
        self.assertEqual(len(rows["employers"]),1)
        self.assertEqual(rows["employers"][0]["count"],2)
        self.assertEqual(rows["employers"][0]["skills"],[("sql",2)])
        self.assertEqual(rows["employers"][0]["levels"],[("junior",2)])
        self.assertEqual(rows["groups"][0]["count"],1)
        with core.connect() as db:
            outreach.install(db,1)
            db.execute("INSERT INTO outreach_companies(name,identity) VALUES('Canonical','canonical')")
            db.execute("""INSERT INTO outreach_sources(job_id,company,applied)
                SELECT id,(SELECT id FROM outreach_companies WHERE identity='canonical'),0 FROM jobs""")
        rows=overview(1,salaries="company")["salaries"]
        self.assertEqual(rows["groups"][0]["segment"], "Canonical")
        self.assertEqual(rows["employers"][0]["count"],3)
