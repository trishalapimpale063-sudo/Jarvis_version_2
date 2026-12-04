import io
import json
import math
import sqlite3
from contextlib import closing
import unittest
import zipfile
from athena import (
    assessment,
    chemistry,
    computing,
    curriculum,
    documents,
    extensions,
    mathematics as m,
    physics,
    planning,
    teaching,
    visuals,
)
from athena.registry import run_local


class Mathematics(unittest.TestCase):
    def test_first_principles(self):
        out = m.first_principles("3*x^3-5*x")
        self.assertEqual(out["data"]["value"], "9*x**2 - 5")
        self.assertEqual(len(out["steps"]), 4)

    def test_real_domain(self):
        self.assertEqual(m.symbolic("solve", "sqrt(x)=x-2")["data"]["solution_set"], "{4}")
        self.assertEqual(
            m.symbolic("solve", "(x-1)/(x-1)=1")["data"]["solution_set"],
            "Union(Interval.open(-oo, 1), Interval.open(1, oo))",
        )
        self.assertEqual(m.symbolic("solve", "x=x+1")["data"]["solution_set"], "EmptySet")

    def test_complex_roots(self):
        self.assertEqual(m.symbolic("solve", "x^2=-1", domain="complex")["data"]["solution_set"], "{-I, I}")

    def test_integral_domains(self):
        self.assertIn("Abs(x)", m.symbolic("integrate", "1/x")["answer"])
        self.assertIn("Abs(x - 1)", m.symbolic("integrate", "1/(x-1)")["answer"])

    def test_ellipse_derivation(self):
        import sympy as sp

        x, y, a, c = sp.symbols("x y a c")
        self.assertEqual(
            sp.expand(
                a * a * ((x - c) ** 2 + y * y)
                - (a * a - c * x) ** 2
                - ((a * a - c * c) * x * x + a * a * y * y - a * a * (a * a - c * c))
            ),
            0,
        )
        d = teaching.teach("ellipse", "derive")
        self.assertTrue(any("a²−cx" in s for s in d["steps"]))
        self.assertTrue(d["assumptions"])

    def test_matrix_polynomial(self):
        self.assertEqual(m.matrix("inverse", [[2, 0], [0, 4]])["data"]["rows"], [["1/2", "0"], ["0", "1/4"]])
        with self.assertRaises(ValueError):
            m.matrix("inverse", [[1, 1], [1, 1]])
        self.assertEqual(m.symbolic("factor", "x^2-1")["data"]["value"], "(x - 1)*(x + 1)")
        self.assertEqual(m.symbolic("expand", "(x+1)^2")["data"]["value"], "x**2 + 2*x + 1")
        self.assertAlmostEqual(float(m.symbolic("approximate", "sqrt(2)")["data"]["value"]), math.sqrt(2))

    def test_expressions_blocked(self):
        for expr in [
            "x.__class__",
            "[1]*8",
            "sum(x)",
            "2**(2**8)",
            "1/0",
            "sqrt(-1)",
            "((2^12)^12)",
            "x if x else 1",
            "9" * 300,
            "(lambda:1)()",
        ]:
            with self.subTest(expr=expr), self.assertRaises((SyntaxError, ValueError)):
                m.parse(expr)

    def test_exact_stats(self):
        self.assertEqual(extensions.stats([1, 2, 3])["data"]["population_variance"], "2/3")
        self.assertEqual(extensions.combinatorics(5, 2)["answer"], "10")


class PhysicalScience(unittest.TestCase):
    def test_conversion_and_assumptions(self):
        self.assertEqual(physics.convert(54, "km/h", "m/s")["answer"], "15 m/s")
        with self.assertRaises(ValueError):
            physics.convert(1, "kg", "s")
        with self.assertRaises(ValueError):
            physics.calculate(
                "torque", {"I": {"value": -1, "unit": "kg*m^2"}, "alpha": {"value": 4, "unit": "rad/s^2"}}
            )

    def test_every_formula(self):
        for form in physics.formula_sheet()["data"]["formulas"]:
            with self.subTest(name=form["name"]):
                result = physics.calculate(form["name"], form["example_inputs"])
                self.assertTrue(result["checks"])
                self.assertEqual(result["assumptions"], [form["conditions"]])

    def test_constants(self):
        self.assertEqual(physics.constant("c")["data"]["value"], "299792458")
        self.assertEqual(extensions.fact_check("c", "3e8", "m/s")["checks"][0]["status"], "failed")

    def test_chemistry(self):
        self.assertEqual(chemistry.atoms("Ca(OH)2"), {"Ca": 1, "O": 2, "H": 2})
        self.assertAlmostEqual(chemistry.molecular_mass("H2O", 18.015)["data"]["value"], 1)
        self.assertEqual(
            chemistry.balance("Ca(OH)2 + HCl -> CaCl2 + H2O")["data"]["coefficients"], [1, 2, 1, 2]
        )
        self.assertEqual(extensions.bond_order(8, 4)["answer"], "2")
        self.assertEqual(run_local("formal_charge", dict(valence=5, nonbonding=0, bonding=8))["answer"], "1")
        for bad in ["Ca()2", "Na02", "Xq", "Mg(OH", "CO2.2H2O"]:
            with self.assertRaises(ValueError):
                chemistry.atoms(bad)

    def test_no_balance(self):
        with self.assertRaises(ValueError):
            chemistry.balance("H2 -> CO2")
        with self.assertRaises(ValueError):
            chemistry.balance("C + O2 -> CO2 + H2O")

    def test_models(self):
        for kind in (
            "ellipse",
            "circle",
            "motion",
            "oscillation",
            "waves",
            "circuit",
            "probability",
            "neuron",
            "tetrahedron",
            "function",
        ):
            with self.subTest(kind=kind):
                d = visuals.chart(kind, {})["data"]
                self.assertTrue(d["points"])
                self.assertEqual(len(d["axes"]), len(d["units"]))
        self.assertIn(None, visuals.chart("function", {"expression": "1/(x-0.01)"})["data"]["points"])
        self.assertEqual(
            visuals.chart("motion", {"duration": 2, "velocity": 3, "acceleration": -1})["data"]["points"][-1],
            [2, 4],
        )
        with self.assertRaises(ValueError):
            visuals.chart("ellipse", {"a": 0})

    def test_trace(self):
        self.assertEqual(computing.trace("binary_search", [1, 3, 5], 5)["data"]["result"], 2)
        self.assertEqual(computing.trace("insertion_sort", [4, 2, 1])["data"]["result"], [1, 2, 4])
        with self.assertRaises(ValueError):
            computing.trace("binary_search", [2, 1], 1)


class Learning(unittest.TestCase):
    def test_ambiguous_options(self):
        q = assessment.question("linear equations", style="mcq", show_key=True)["data"]
        self.assertTrue(assessment.validate_options(q["ticket"], q["options"])["data"]["valid"])
        k = q["expected_answer"]
        self.assertFalse(assessment.validate_options(q["ticket"], [k, k + "+0", "0"])["data"]["valid"])

    def test_extra_visuals(self):
        self.assertAlmostEqual(visuals.chart("ball", {})["data"]["points"][-1][1], 0)
        self.assertEqual(visuals.chart("vectors", {})["data"]["points"][-1], [1, 3])
        self.assertEqual(visuals.chart("orbital", {})["data"]["points"][0], [0, 1])
        self.assertIn([1, 0, 1, 0], visuals.chart("electric_field", {})["data"]["points"])

    def test_practice_keys(self):
        for topic in assessment.TOPICS:
            for seed in (0, 4, 300):
                q = assessment.question(topic, seed, style="mcq", show_key=True)["data"]
                self.assertEqual(len(set(q["options"])), 4)
                result = assessment.evaluate(
                    q["ticket"], q["expected_answer"], assessment.item(**q["ticket"])["unit"]
                )
                self.assertEqual(result["data"]["verdict"], "correct")

    def test_grading_domains_work_units(self):
        t = assessment.question("derivative", show_key=True)["data"]
        key = t["expected_answer"]
        self.assertEqual(assessment.evaluate(t["ticket"], f"({key})*x/x")["data"]["observed_gap"], "domain")
        self.assertEqual(assessment.evaluate(t["ticket"], f"({key})+0")["data"]["verdict"], "correct")
        self.assertEqual(
            assessment.evaluate(t["ticket"], key, work=["1+2=4"])["data"]["observed_gap"],
            "intermediate equality",
        )
        q = assessment.question("torque", show_key=True)["data"]
        self.assertEqual(
            assessment.evaluate(q["ticket"], q["expected_answer"], "kg")["data"]["observed_gap"], "unit"
        )

    def test_planner_bounds(self):
        d = planning.plan(
            ["torque"], 45, 3, "2026-11-30", prerequisites={"torque": ["units"]}, unavailable=["2026-12-01"]
        )["data"]
        self.assertEqual(d["ordered_topics"], ["units", "torque"])
        self.assertEqual(d["days"][1]["blocks"], [])
        self.assertTrue(all(sum(b["minutes"] for b in day["blocks"]) <= 45 for day in d["days"]))
        with self.assertRaises(ValueError):
            planning.plan(["x"], 30, prerequisites={"x": ["y"], "y": ["x"]})
        self.assertEqual(
            planning.review("Torque", "again", 15, today="2026-01-31")["data"]["due"], "2026-02-01"
        )

    def test_adaptive_and_rubric(self):
        self.assertNotEqual(
            teaching.teach("ellipse", "beginner")["answer"],
            teaching.teach("ellipse", confused=True)["answer"],
        )
        self.assertNotIn("x²/a²", teaching.teach("ellipse", "socratic")["answer"])
        self.assertEqual(
            assessment.evaluate(assessment.question("ellipse")["data"]["ticket"], "My derivation")["data"][
                "verdict"
            ],
            "review_required",
        )
        self.assertEqual(len(extensions.exam(["torque", "loops"], 3)["data"]["questions"]), 3)
        self.assertNotEqual(
            extensions.flashcard("ellipse")["answer"], extensions.flashcard("ellipse", True)["answer"]
        )


class Documents(unittest.TestCase):
    def test_office_and_csv(self):
        def office(entries):
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as z:
                for k, v in entries.items():
                    z.writestr(k, v)
            return out.getvalue()

        word = office({"word/document.xml": "<doc><p><t>Q6. Find x. [3 marks]</t></p></doc>"})
        xlsx = office(
            {
                "xl/worksheets/sheet1.xml": '<s><row r="2"><c t="inlineStr"><is><t>Q4. Find x? [2 marks]</t></is></c></row></s>'
            }
        )
        for name, data, number in [
            ("a.docx", word, "6"),
            ("b.xlsx", xlsx, "4"),
            ("c.csv", b"question,number,marks,topic\nFind x?,10,2,algebra", "10"),
        ]:
            out = documents.search_documents({name: data}, kind="question")
            self.assertEqual(out["data"]["matches"][0]["number"], number)

    def test_pdf_locator(self):
        try:
            from pypdf import PdfWriter
        except ImportError:
            self.skipTest("PDF extra missing")
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        w = PdfWriter()
        p = w.add_blank_page(400, 400)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        p[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 20 200 Td (Q3. Find x. [2 marks]) Tj ET")
        p[NameObject("/Contents")] = w._add_object(stream)
        out = io.BytesIO()
        w.write(out)
        hit = documents.search_documents({"a.pdf": out.getvalue()}, kind="question")["data"]["matches"][0]
        self.assertEqual((hit["number"], hit["location"]), ("3", "PDF page 1"))

    def test_index_refresh_and_grants(self):
        with closing(sqlite3.connect(":memory:")) as db:
            index = documents.Index(db)
            for name in ["a.md", "b.md"]:
                index.ingest(name, b"# Algebra\nQ1. Solve x. [2 marks]")
            index.ingest("a.md", b"# Algebra\nQ2. Find y. [3 marks]")
            d = index.search(["a.md"], kind="question")["data"]["matches"]
            self.assertEqual([r["number"] for r in d], ["2"])
            with self.assertRaises(ValueError):
                index.search(["a.md"], bank="b.md")

    def test_catalog(self):
        row = curriculum.builtin()[-1]
        self.assertEqual(row["kind"], "official_exemplar")
        self.assertTrue(curriculum.lookup("NCERT Class 11", 2025, "ellipse")["data"]["entries"])
        imported = curriculum.imported(json.dumps([row | {"kind": "official_syllabus"}]).encode())
        self.assertEqual(imported[0]["kind"], "user_supplied_mapping")
