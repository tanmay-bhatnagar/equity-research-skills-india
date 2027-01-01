"""Fictional company fixtures only. Provider calls are simulated in memory."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"shared"))
import company57 as co
import quality
import route_material as rm
import stockscans_fetch as sf
from export_check import verify_export
import test_quality


class Company(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = self.root/"processed"
        self.base.mkdir()
        (self.root/"raw").mkdir()
        self.c = dict(scope="company", workflow_version=co.VERSION, company="A", status="collecting")
        self.s = dict(cutoff="2025-09-30", confirmation=True, peers={"direct":["B"]},
                      soic_material={"issuers":["A","B"]},
                      periods={"collection":dict(annual_years=1, quarters=1, baseline_quarters=0,
                          transcript_pages="all", annual_labels=["FY25"], quarter_labels=["Q1 FY26"],
                          **{"from":"2024-04-01"})})
        self.save("cycle",self.c)
        self.save("research_spec",self.s)

    def save(self,k,x):
        (self.base/(k+".json")).write_text(json.dumps(x))

    def load(self,k):
        return json.loads((self.base/(k+".json")).read_text())

    def test_scope(self):
        self.assertTrue(quality.managed(self.c))
        self.assertTrue(quality.written(self.c))
        self.assertFalse(quality.lean(self.c))
        self.assertFalse(co.active(dict(self.c,workflow_version="5.3.0")))
        with self.assertRaises(ValueError): co.active(dict(self.c,scope="industry"))
        self.s["peers"]["direct"].append("C")
        with self.assertRaisesRegex(ValueError,"peers"): co.universe(self.s,self.c)

    def test_collection_with_mock(self):
        client=Mock()
        client.call.return_value="Consolidated annual FY25 Revenue 123, operating profit 35, profit after tax 20. All values in units."
        sf.preflight(self.root,client)
        ns=SimpleNamespace(study=self.root, max_age_hours=1, issuers=None, only="guidance",
                           sleep=0, retry_empty=False)
        client.call.side_effect=["Company A guidance "*10,"Company B guidance "*10]
        with patch.object(sf,"connect",return_value=client), contextlib.redirect_stdout(io.StringIO()):
            sf.collect(ns)
        self.assertEqual(set(self.load("research_spec")["soic_material"]["reports"]),{"A","B"})
        self.assertNotIn("collection_review",self.load("cycle"))
        self.assertEqual(self.load("cycle")["provider_calls"],3)
        client.call.side_effect=sf.Stop("provider unavailable")
        ns.only="forensic"
        with patch.object(sf,"connect",return_value=client),contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit): sf.collect(ns)
        self.assertEqual(self.load("cycle")["status"],"blocked")
        self.assertFalse(sf.fresh(self.base,1))

    def test_preflight(self):
        client=Mock()
        with self.assertRaises(sf.Stop): sf.preflight(self.root,client,"B")
        client.call.assert_not_called()
        client.call.return_value="statement unavailable"
        with self.assertRaises(sf.Stop): sf.preflight(self.root,client)
        self.assertEqual(self.load("cycle")["status"],"blocked")

    def test_four_reports_only(self):
        collector=sf.Collector(self.root,Mock(),0)
        with patch.object(collector,"fetch") as fetch, patch.object(collector,"concalls"), \
                patch.object(collector,"interviews"), patch.object(collector,"deep_dive") as deep:
            for issuer in ("A","B"):
                collector.issuer(issuer)
            deep.assert_not_called()
            reports=[call.args[2]["reportType"] for call in fetch.call_args_list
                     if call.args[1]=="getCompanyReport"]
            self.assertEqual(reports,["businessOverview","growthCatalysts","guidance","forensic"]*2)
        with self.assertRaises(ValueError): collector.deep_dive("A")

    def test_role_routes(self):
        for title in ("guidance","forensic","concallSummary","segments","deepDive revenue","growthCatalysts","broker"):
            (self.root/"raw"/title).write_text(title)
            rm.register(self.root,dict(id=title,path="raw/"+title,issuer="A",title=title,
                        source_type="broker" if title=="broker" else "stockscans_report"))
        rm.route(self.root,budget=1)
        routes=rm.load_routes(self.base)
        self.assertEqual({k:v["owner"] for k,v in routes.items()},dict(guidance="management",
            forensic="management",concallSummary="management",segments="finance",
            growthCatalysts="business",broker="business"))
        self.save("intelligence_business",dict(guidance={}))
        with self.assertRaisesRegex(ValueError,"Wrong extraction owner"): rm.merge(self.root)

    def test_document_slots(self):
        docs=co.documents(self.base,self.s,self.c)
        self.assertEqual(len(docs),8)
        self.assertTrue(all(k.startswith("A /") for k in docs))
        with self.assertRaisesRegex(ValueError,"Missing document"): co.documents(self.base,self.s,self.c,True)
        for entry in docs.values():
            entry.update(status="Not located",note="Checked issuer and exchange archives")
        docs["A / transcript / Q1 FY26"].update(status="Located",urls=["https://issuer.example/call"])
        self.save("documents",docs)
        with self.assertRaisesRegex(ValueError,"No focal financial"): co.documents(self.base,self.s,self.c,True)
        (self.root/"raw"/"filing").write_text("Fictional results")
        rm.register(self.root,dict(id="result",issuer="A",path="raw/filing",source_type="financial results",
                    period="Q1 FY26",read_status="reviewed",publication_date="2025-07-31",url="https://issuer.example/result"))
        docs["A / financial results / Q1 FY26"].update(status="Registered",sources=["result"])
        self.save("documents",docs)
        with self.assertRaisesRegex(ValueError,"Unread original"): co.documents(self.base,self.s,self.c,True)

    def test_verdict(self):
        source=dict(issuer="A",url="https://issuer.example/report",read_status="reviewed",
                    source_type="transcript",publication_date="2025-01-01")
        sources=dict(a=source,b=dict(source,source_type="financial results",publication_date="2025-05-01"))
        row=dict(independent_verdict="Delivered",date="2025-01-01",original_deadline="March 2025",
                 expected_outcome="Units shipped",progress="Shipments verified",source_id="a",outcome_source_ids="b")
        def check(): co.commitment("promise",row,sources,"A",date(2025,6,1))
        check()
        for verdict in ("Delivered","Missed","Partly delivered"):
            row.update(independent_verdict=verdict,outcome_source_ids="NA")
            with self.assertRaises(ValueError): check()
        row.update(outcome_source_ids="b")
        sources["b"]["source_type"]="stockscans_report"
        with self.assertRaises(ValueError): check()
        row.update(independent_verdict="Not yet due",outcome_source_ids="NA")
        check()

    def test_missed_requires_due_date_and_timely_evidence(self):
        source=dict(issuer="A",url="https://issuer.example/call",read_status="reviewed",
                    source_type="transcript",publication_date="2025-01-01")
        sources=dict(a=source,b=dict(source,publication_date="2025-05-01"))
        row=dict(independent_verdict="Missed",date="2025-01-01",original_deadline="March 2026",
                 expected_outcome="Units shipped",progress="No shipments yet",source_id="a",outcome_source_ids="b")
        def check(cutoff): co.commitment("promise",row,sources,"A",cutoff)
        with self.assertRaisesRegex(ValueError,"deadline"): check(date(2025,6,30))
        with self.assertRaisesRegex(ValueError,"outcome"): check(date(2026,4,1))
        sources["b"]["publication_date"]="2026-03-30"
        with self.assertRaises(ValueError): check(date(2026,4,1))
        sources["b"]["publication_date"]="2026-04-01"
        for deadline in ("March 2026","2026-03-31","FY26","Q4 FY26"):
            row["original_deadline"]=deadline
            check(date(2026,4,1))
        row["original_deadline"]="eventually"
        with self.assertRaises(ValueError): check(date(2026,4,1))

    def test_early_abandonment_requires_explicit_outcome_reference(self):
        source=dict(issuer="A",url="https://issuer.example/filing",read_status="reviewed",
                    source_type="filing",publication_date="2025-01-01")
        sources=dict(a=source,b=dict(source,publication_date="2025-05-01"))
        row=dict(independent_verdict="Missed",date="2025-01-01",original_deadline="March 2026",
                 expected_outcome="Units shipped",progress="Abandoned [b] p.4, project cancelled",
                 source_id="a",outcome_source_ids="b")
        def check(): co.commitment("promise",row,sources,"A",date(2025,6,30))
        check()
        for text in ("Abandoned [a] p.4","Abandoned [b]","Timing revised","Not abandoned"):
            row["progress"]=text
            with self.assertRaises(ValueError): check()

    def test_returns_require_same_reporting_basis(self):
        profit=dict(unit="INR",basis="consolidated",period="FY25")
        capital=dict(profit,period="FY25 average")
        for formula in ("roe","roce"):
            with self.subTest(formula=formula):
                co.comparable("return",dict(formula=formula),[profit,capital])
                with self.assertRaisesRegex(ValueError,"reporting basis"):
                    co.comparable("return",dict(formula=formula),[profit,dict(capital,basis="standalone")])

    def test_comparability(self):
        x=dict(basis="group",unit="INR",period="Q1 FY25",period_end="2024-06-30")
        y=dict(x,period="Q1 FY26",period_end="2025-06-30")
        co.comparable("sales",dict(formula="growth"),[y,x])
        for bad in [dict(x,basis="parent"),dict(x,unit="USD"),dict(x,period="FY25")]:
            with self.assertRaises(ValueError): co.comparable("sales",dict(formula="growth"),[y,bad])
        with self.assertRaises(ValueError): co.comparable("margin",dict(formula="margin"),[y,x])

    def test_reviewers(self):
        fixture=test_quality.Quality()
        fixture.setUp()
        c=dict(fixture.c,**self.c)
        c["authors"].update(finance="fin",management="mgr",business="biz")
        quality.approve(c,fixture.r,fixture.stamp,True)
        for r in ["mgr","research","completeness"]:
            fixture.r["presentation"]["reviewer"]=r
            with self.assertRaises(ValueError): quality.approve(c,fixture.r,fixture.stamp,True)

    def test_usage_includes_written_sources(self):
        import usage
        self.save("cycle",dict(self.c,start_timestamp="2025-09-29T10:00:00+05:30",
                  workers=[dict(role="lead",phase="collection")]))
        self.save("intelligence",{})
        rm.write_rows(self.base/"routing.csv",rm.FIELDS,[])
        with contextlib.redirect_stdout(io.StringIO()):
            usage.main([str(self.root),"--through","2025-09-29T10:01:00+05:30"])
        data=self.load("usage")
        self.assertIn("material_funnel",data)
        self.assertIn("collection",data["stage_usage"])
        self.assertFalse(data["benchmark_ready"])

    def test_visible_title(self):
        path=self.root/"example.pptx"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("ppt/presentation.xml",'<p xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sldIdLst><sldId r:id="a"/></sldIdLst></p>')
            z.writestr("ppt/_rels/presentation.xml.rels",'<rels><rel Id="a" Target="slides/one.xml"/></rels>')
            z.writestr("ppt/slides/one.xml",'<sld><sp><nvSpPr><cNvPr name="Heading"/></nvSpPr><t>Margin fell</t></sp></sld>')
        verify_export(path,[dict(topic="Margin fell")],{}, {},check_titles=True)
        with self.assertRaisesRegex(ValueError,"title"):
            verify_export(path,[dict(topic="Margin rose")],{}, {},check_titles=True)
